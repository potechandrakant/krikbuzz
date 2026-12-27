
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.main import restart_match
from app.models import Ball, Innings, Match, Player, User


@pytest.mark.asyncio
async def test_restart_archives_delivery_history_and_starts_first_innings():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        db.add(Match(
            id="demo",
            title="India vs Australia",
            team_a="India",
            team_b="Australia",
            venue="Wankhede",
            match_format="T20",
            status="completed",
            current_innings=2,
        ))

        db.add_all([
            Player(id="virat", name="Virat Kohli", team="India", role="batter"),
            Player(id="rohit", name="Rohit Sharma", team="India", role="batter"),
            Player(id="smith", name="Steve Smith", team="Australia", role="batter"),
            Player(id="warner", name="David Warner", team="Australia", role="batter"),
            Player(id="bumrah", name="Jasprit Bumrah", team="India", role="bowler"),
            Player(id="cummins", name="Pat Cummins", team="Australia", role="bowler"),
        ])
        await db.flush()

        first = Innings(
            match_id="demo",
            innings_number=1,
            batting_team="India",
            bowling_team="Australia",
            total_runs=100,
            wickets=10,
            legal_balls=120,
            status="completed",
        )
        second = Innings(
            match_id="demo",
            innings_number=2,
            batting_team="Australia",
            bowling_team="India",
            total_runs=80,
            wickets=10,
            legal_balls=120,
            status="completed",
        )
        db.add_all([first, second])
        await db.flush()

        db.add(Ball(
            match_id="demo",
            innings_id=first.id,
            seq=42,
            over_number=1,
            ball_number=1,
            batsman_runs=4,
            total_runs=4,
        ))
        await db.commit()

        admin = User(
            name="Admin",
            email="admin@example.com",
            password_hash="hashed",
            role="admin",
        )

        result = await restart_match("demo", admin, db)

        active_match = await db.scalar(
            select(Match).where(Match.id == "demo")
        )
        active_innings = (
            await db.scalars(
                select(Innings).where(Innings.match_id == "demo")
            )
        ).all()
        archived_ball = await db.scalar(
            select(Ball).where(
                Ball.match_id == result["archivedMatchId"]
            )
        )

        assert result["status"] == "live"
        assert active_match.current_innings == 1
        assert active_match.status == "live"
        assert len(active_innings) == 1

        new_innings = active_innings[0]
        assert new_innings.innings_number == 1
        assert new_innings.striker_id == "virat"
        assert new_innings.non_striker_id == "rohit"

        assert archived_ball.seq == 42

    await engine.dispose()
