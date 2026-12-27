import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import main
from app.core.database import Base
from app.models import Ball, Innings, Match, Player, Prediction, User


async def make_database(monkeypatch, batter_count=11):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def no_broadcast(match_id, event):
        return None

    monkeypatch.setattr(main, "broadcast", no_broadcast)

    db = session_factory()
    db.add(Match(
        id="demo", title="India vs Australia", team_a="India",
        team_b="Australia", venue="Wankhede", match_format="T20",
        status="live", current_innings=1,
    ))
    db.add_all([
        Player(id=f"batter{i:02}", name=f"Batter {i}", team="India", role="batter")
        for i in range(1, batter_count + 1)
    ])
    db.add(Player(id="cummins", name="Pat Cummins", team="Australia", role="bowler"))
    await db.flush()
    innings = Innings(
        match_id="demo", innings_number=1, batting_team="India",
        bowling_team="Australia", striker_id="batter01",
        non_striker_id="batter02" if batter_count >= 2 else None,
        status="live",
    )
    db.add(innings)
    await db.commit()
    return engine, db, innings


@pytest.mark.asyncio
async def test_wicket_replacement_never_reuses_a_dismissed_batter(monkeypatch):
    engine, db, innings = await make_database(monkeypatch, batter_count=6)
    monkeypatch.setattr(main.random, "choice", lambda choices: "W")

    dismissed = set()
    for _ in range(4):
        event = await main.generate_ball(db)
        assert event is not None
        latest_ball = await db.scalar(
            select(Ball).where(Ball.match_id == "demo").order_by(Ball.seq.desc())
        )
        assert latest_ball.is_wicket is True
        assert latest_ball.batter_id not in dismissed
        dismissed.add(latest_ball.batter_id)
        await db.refresh(innings)
        assert innings.striker_id not in dismissed
        assert innings.non_striker_id not in dismissed

    assert len(dismissed) == 4
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_wide_does_not_advance_legal_ball_but_advances_sequence(monkeypatch):
    engine, db, innings = await make_database(monkeypatch, batter_count=2)
    monkeypatch.setattr(main.random, "choice", lambda choices: "WD")

    first = await main.generate_ball(db)
    second = await main.generate_ball(db)
    await db.refresh(innings)
    balls = (await db.scalars(select(Ball).where(Ball.match_id == "demo").order_by(Ball.seq))).all()

    assert [first["seq"], second["seq"]] == [1, 2]
    assert first["type"] == "ball"
    assert first["isLegal"] is False
    assert first["extraType"] == "WD"
    assert first["createdAt"]
    assert [ball.is_legal for ball in balls] == [False, False]
    assert [ball.ball_number for ball in balls] == [1, 1]
    assert innings.legal_balls == 0
    assert innings.total_runs == 2
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome,randint_value,expected_total,expected_batter,expected_extra,expected_legal",
    [
        (0, 0, 0, 0, None, True),
        (1, 0, 1, 1, None, True),
        (2, 0, 2, 2, None, True),
        (3, 0, 3, 3, None, True),
        (4, 0, 4, 4, None, True),
        (6, 0, 6, 6, None, True),
        ("WD", 0, 1, 0, "WD", False),
        ("NB", 2, 3, 2, "NB", False),
        ("B", 2, 2, 0, "B", True),
        ("LB", 2, 2, 0, "LB", True),
    ],
)
async def test_delivery_scoring_rules(
    monkeypatch, outcome, randint_value, expected_total,
    expected_batter, expected_extra, expected_legal,
):
    engine, db, innings = await make_database(monkeypatch, batter_count=11)
    monkeypatch.setattr(main.random, "choice", lambda choices: outcome)
    monkeypatch.setattr(main.random, "randint", lambda low, high: randint_value)

    event = await main.generate_ball(db)
    ball = await db.scalar(select(Ball).where(Ball.match_id == "demo"))
    await db.refresh(innings)

    assert event["runs"] == expected_total
    assert ball.total_runs == expected_total
    assert ball.batsman_runs == expected_batter
    assert ball.extra_type == expected_extra
    assert ball.is_legal is expected_legal
    assert innings.total_runs == expected_total
    assert innings.legal_balls == int(expected_legal)
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_single_rotates_strike(monkeypatch):
    engine, db, innings = await make_database(monkeypatch, batter_count=11)
    monkeypatch.setattr(main.random, "choice", lambda choices: 1)

    await main.generate_ball(db)
    await db.refresh(innings)

    assert innings.striker_id == "batter02"
    assert innings.non_striker_id == "batter01"
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_sixth_legal_ball_changes_ends(monkeypatch):
    engine, db, innings = await make_database(monkeypatch, batter_count=11)
    innings.legal_balls = 5
    await db.commit()
    monkeypatch.setattr(main.random, "choice", lambda choices: 0)

    event = await main.generate_ball(db)
    await db.refresh(innings)

    assert event["over"] == 1
    assert event["ball"] == 6
    assert innings.legal_balls == 6
    assert innings.striker_id == "batter02"
    assert innings.non_striker_id == "batter01"
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_innings_ends_when_no_replacement_batter_is_available(monkeypatch):
    engine, db, innings = await make_database(monkeypatch, batter_count=2)
    monkeypatch.setattr(main.random, "choice", lambda choices: "W")

    await main.generate_ball(db)
    await db.refresh(innings)
    match = await db.get(Match, "demo")

    assert innings.status == "completed"
    assert innings.wickets == 1
    assert innings.striker_id is None
    assert match.current_innings == 2
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_seed_demo_creates_eleven_batting_players_per_team(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        await main.seed_demo(db)
        india_count = await db.scalar(
            select(func.count(Player.id)).where(Player.team == "India")
        )
        australia_count = await db.scalar(
            select(func.count(Player.id)).where(Player.team == "Australia")
        )
        assert india_count == 11
        assert australia_count == 11

    await engine.dispose()


@pytest.mark.asyncio
async def test_ten_wickets_complete_first_innings(monkeypatch):
    engine, db, innings = await make_database(monkeypatch, batter_count=11)
    db.add_all([
        Player(id="smith", name="Steve Smith", team="Australia", role="batter"),
        Player(id="warner", name="David Warner", team="Australia", role="batter"),
    ])
    await db.commit()
    monkeypatch.setattr(main.random, "choice", lambda choices: "W")

    for _ in range(10):
        event = await main.generate_ball(db)
        assert event is not None

    await db.refresh(innings)
    match = await db.get(Match, "demo")
    second_innings = await db.scalar(
        select(Innings).where(
            Innings.match_id == "demo",
            Innings.innings_number == 2,
        )
    )

    assert innings.wickets == 10
    assert innings.status == "completed"
    assert match.current_innings == 2
    assert second_innings is not None
    assert second_innings.status == "live"
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_120th_legal_ball_completes_first_innings(monkeypatch):
    engine, db, innings = await make_database(monkeypatch, batter_count=11)
    db.add_all([
        Player(id="smith", name="Steve Smith", team="Australia", role="batter"),
        Player(id="warner", name="David Warner", team="Australia", role="batter"),
    ])
    innings.legal_balls = 119
    await db.commit()
    monkeypatch.setattr(main.random, "choice", lambda choices: 0)

    event = await main.generate_ball(db)
    await db.refresh(innings)
    match = await db.get(Match, "demo")
    second_innings = await db.scalar(
        select(Innings).where(
            Innings.match_id == "demo",
            Innings.innings_number == 2,
        )
    )

    assert event["over"] == 20
    assert event["ball"] == 6
    assert innings.legal_balls == 120
    assert innings.status == "completed"
    assert match.current_innings == 2
    assert second_innings is not None
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_second_innings_target_and_chase_completion(monkeypatch):
    engine, db, first_innings = await make_database(monkeypatch, batter_count=11)

    # Add the second-innings batting pair and the India bowler used by the simulator.
    db.add_all([
        Player(id="smith", name="Steve Smith", team="Australia", role="batter"),
        Player(id="warner", name="David Warner", team="Australia", role="batter"),
        Player(id="bumrah", name="Jasprit Bumrah", team="India", role="bowler"),
    ])
    first_innings.total_runs = 5
    first_innings.legal_balls = 119
    await db.commit()

    monkeypatch.setattr(main.random, "choice", lambda choices: 0)
    await main.generate_ball(db)  # Completes the first innings at 120 legal balls.

    second_innings = await db.scalar(
        select(Innings).where(
            Innings.match_id == "demo",
            Innings.innings_number == 2,
        )
    )
    assert second_innings is not None
    assert second_innings.striker_id == "smith"
    assert second_innings.non_striker_id == "warner"

    # Set the chase one run short, then score the winning run.
    second_innings.total_runs = 5
    await db.commit()
    monkeypatch.setattr(main.random, "choice", lambda choices: 1)
    await main.generate_ball(db)

    match = await db.get(Match, "demo")
    await db.refresh(second_innings)
    await db.refresh(first_innings)
    detail = await main.match_detail("demo", db)

    assert second_innings.total_runs == 6
    assert second_innings.status == "completed"
    assert match.status == "completed"
    assert detail["scorecards"][1]["target"] == 6
    assert detail["result"] == "Australia won by 10 wickets"
    await db.close()
    await engine.dispose()


@pytest.mark.asyncio
async def test_finish_innings_voids_only_pending_predictions_for_that_innings(
    monkeypatch,
):
    engine, db, innings = await make_database(monkeypatch)

    user = User(
        name="Test User",
        email="prediction-test@example.com",
        password_hash="test-hash",
        role="fan",
    )
    db.add(user)
    await db.flush()

    pending_current = Prediction(
        user_id=user.id,
        match_id="demo",
        innings_number=1,
        over_number=1,
        bucket="6-10",
        points=0,
        status="pending",
    )

    scored_current = Prediction(
        user_id=user.id,
        match_id="demo",
        innings_number=1,
        over_number=2,
        bucket="0-5",
        points=10,
        status="scored",
    )

    pending_next = Prediction(
        user_id=user.id,
        match_id="demo",
        innings_number=2,
        over_number=1,
        bucket="11+",
        points=0,
        status="pending",
    )

    db.add_all([pending_current, scored_current, pending_next])
    await db.commit()

    match = await db.get(Match, "demo")
    await main.finish_innings(db, match, innings)

    await db.refresh(pending_current)
    await db.refresh(scored_current)
    await db.refresh(pending_next)

    assert pending_current.status == "void"
    assert pending_current.points == 0

    assert scored_current.status == "scored"
    assert scored_current.points == 10

    assert pending_next.status == "pending"
    assert pending_next.points == 0

    await db.close()
    await engine.dispose()
