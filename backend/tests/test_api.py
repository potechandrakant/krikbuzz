import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.core.security import create_token
from app.main import app, seed_demo
from app.moderation import moderation_reason
from app.models import Ball, Innings, Prediction, User


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with session_factory() as db:
        await seed_demo(db)

    async def override_get_db():
        async with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    yield session_factory
    app.dependency_overrides.pop(get_db, None)
    await engine.dispose()


@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_cors_rejects_unconfigured_origin():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.options(
            "/api/health",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "GET",
            },
        )
    assert response.headers.get("access-control-allow-origin") is None


@pytest.mark.asyncio
async def test_signup_login_and_match_contract():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "fan@example.com",
            "password": "SecurePassword123",
            "name": "Cricket Fan",
        })
        assert signup.status_code == 200
        assert signup.json()["user"]["role"] == "fan"
        token = signup.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        profile = await client.get("/api/auth/me", headers=headers)
        updated_profile = await client.patch(
            "/api/auth/me",
            json={"name": "  Score Fan  "},
            headers=headers,
        )
        persisted_profile = await client.get("/api/auth/me", headers=headers)
        invalid_profile = await client.patch(
            "/api/auth/me",
            json={"name": "   "},
            headers=headers,
        )
        assert profile.status_code == 200
        assert updated_profile.status_code == 200
        assert updated_profile.json()["name"] == "Score Fan"
        assert updated_profile.json()["email"] == "fan@example.com"
        assert updated_profile.json()["role"] == "fan"
        assert persisted_profile.json()["name"] == "Score Fan"
        assert invalid_profile.status_code == 422
        duplicate_signup = await client.post("/api/auth/signup", json={
            "email": "fan@example.com",
            "password": "SecurePassword123",
        })
        assert duplicate_signup.status_code == 409
        login = await client.post("/api/auth/login", json={
            "email": "fan@example.com",
            "password": "SecurePassword123",
        })
        assert login.status_code == 200
        matches = await client.get("/api/matches")
        match = await client.get("/api/matches/demo")
        leaderboard = await client.get("/api/matches/demo/leaderboard")
        answer = await client.post(
            "/api/matches/demo/ask",
            json={"question": "What is the score?"},
            headers={"Authorization": f"Bearer {login.json()['token']}"},
        )
        assert matches.status_code == 200
        assert match.status_code == 200
        assert match.json()["scorecards"][0]["innings"] == 1
        assert match.json()["recent"] == []
        assert leaderboard.status_code == 200
        assert answer.status_code == 200

        assert answer.status_code == 200
        assert answer.json()["answer"]
        assert "0/0" in answer.json()["answer"]

        simulator = await client.post(
            "/api/matches/demo/simulate?action=stop",
            headers={"Authorization": f"Bearer {login.json()['token']}"},
        )
        assert simulator.status_code == 403


@pytest.mark.asyncio
async def test_admin_stats_rejects_fans_and_signup_cannot_assign_admin_role(setup_db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "rolecheck@example.com",
            "password": "SecurePassword123",
            "role": "admin",
        })
        assert signup.status_code == 200
        assert signup.json()["user"]["role"] == "fan"
        fan_headers = {"Authorization": f"Bearer {signup.json()['token']}"}
        denied = await client.get("/api/admin/stats", headers=fan_headers)

        async with setup_db() as db:
            admin = User(
                name="Admin",
                email="rolecheck-admin@example.com",
                password_hash="unused-test-password-hash",
                role="admin",
            )
            db.add(admin)
            await db.commit()

        admin_headers = {"Authorization": f"Bearer {create_token(admin.id)}"}
        allowed = await client.get("/api/admin/stats", headers=admin_headers)
        stopped = await client.post(
            "/api/matches/demo/simulate?action=stop",
            headers=admin_headers,
        )
        started = await client.post(
            "/api/matches/demo/simulate?action=start",
            headers=admin_headers,
        )

    assert denied.status_code == 403
    assert allowed.status_code == 200
    assert allowed.json()["users"] == 2
    assert stopped.status_code == 200
    assert stopped.json()["running"] is False
    assert started.status_code == 200
    assert started.json()["running"] is True


@pytest.mark.asyncio
async def test_ball_history_has_per_delivery_totals_and_innings(setup_db):
    async with setup_db() as db:
        first_innings = await db.scalar(
            select(Innings).where(Innings.match_id == "demo", Innings.innings_number == 1)
        )
        assert first_innings is not None
        second_innings = Innings(
            match_id="demo",
            innings_number=2,
            batting_team="Australia",
            bowling_team="India",
            total_runs=3,
            wickets=0,
            legal_balls=1,
        )
        await db.execute(text("PRAGMA ignore_check_constraints = ON"))
        legacy_extra_innings = Innings(
            match_id="demo",
            innings_number=3,
            batting_team="India",
            bowling_team="Australia",
            total_runs=1,
            wickets=0,
            legal_balls=1,
        )
        db.add_all([second_innings, legacy_extra_innings])
        await db.flush()
        first_innings.total_runs = 4
        first_innings.wickets = 1
        first_innings.legal_balls = 2
        db.add_all([
            Ball(match_id="demo", innings_id=first_innings.id, seq=1, over_number=1, ball_number=1, total_runs=4),
            Ball(match_id="demo", innings_id=first_innings.id, seq=2, over_number=1, ball_number=2, is_wicket=True),
            Ball(match_id="demo", innings_id=second_innings.id, seq=3, over_number=1, ball_number=1, total_runs=3),
            Ball(match_id="demo", innings_id=legacy_extra_innings.id, seq=4, over_number=1, ball_number=1, total_runs=1),
        ])
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/matches/demo/balls?since=0")
        replay = await client.get("/api/matches/demo/balls?since=2")

    assert response.status_code == 200
    balls = response.json()["balls"]
    assert [(ball["innings"], ball["totalRuns"], ball["wickets"]) for ball in balls] == [
        (1, 4, 0),
        (1, 4, 1),
        (2, 3, 0),
    ]
    assert [ball["seq"] for ball in replay.json()["balls"]] == [3]


@pytest.mark.asyncio
async def test_predictions_are_limited_to_the_next_over(setup_db):
    async with setup_db() as db:
        innings = await db.scalar(
            select(Innings).where(Innings.match_id == "demo", Innings.innings_number == 1)
        )
        assert innings is not None
        innings.legal_balls = 1
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "predictor@example.com",
            "password": "SecurePassword123",
        })
        token = signup.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        wrong_over = await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "6-10"},
            headers=headers,
        )
        next_over = await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 2, "bucket": "6-10"},
            headers=headers,
        )
        duplicate_prediction = await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 2, "bucket": "6-10"},
            headers=headers,
        )
        history = await client.get("/api/matches/demo/predictions/mine", headers=headers)
        invalid_bucket = await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 2, "bucket": "invalid"},
            headers=headers,
        )

    assert wrong_over.status_code == 409
    assert next_over.status_code == 200
    assert duplicate_prediction.status_code == 409
    assert history.status_code == 200
    assert history.json() == [
        {"innings": 1, "over": 2, "bucket": "6-10", "points": 0, "status": "pending"}
    ]
    assert invalid_bucket.status_code == 422


@pytest.mark.asyncio
async def test_signup_rejects_passwords_over_bcrypt_limit():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/auth/signup", json={
            "email": "long-password@example.com",
            "password": "a" * 73,
        })
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_escapes_markup_and_rejects_blocked_messages():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "chatfan@example.com",
            "password": "SecurePassword123",
        })
        headers = {"Authorization": f"Bearer {signup.json()['token']}"}
        harmless = await client.post(
            "/api/matches/demo/chat",
            json={"text": "<b>stupid shot</b>"},
            headers=headers,
        )
        blocked = await client.post(
            "/api/matches/demo/chat",
            json={"text": "go die"},
            headers=headers,
        )
        history = await client.get("/api/matches/demo/chat", headers=headers)
        missing_match = await client.post(
            "/api/matches/unknown/chat",
            json={"text": "great shot"},
            headers=headers,
        )

    assert harmless.status_code == 200
    assert harmless.json()["text"] == "&lt;b&gt;stupid shot&lt;/b&gt;"
    assert blocked.status_code == 422
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["text"] == "&lt;b&gt;stupid shot&lt;/b&gt;"
    assert missing_match.status_code == 404


@pytest.mark.parametrize("message", [
    "go die",
    "I will hurt you",
    "you are a moron",
    "KILL...YOU",
])
def test_moderation_blocks_direct_abuse(message):
    assert moderation_reason(message) == "abusive"


@pytest.mark.parametrize("message", [
    "Great shot, what a stupid shot!",
    "SIX!",
    "The bowler should attack the stumps now.",
    "You are playing brilliantly today.",
])
def test_moderation_allows_cricket_chat_and_non_targeted_words(message):
    assert moderation_reason(message) is None


@pytest.mark.parametrize("message", [
    "BUY BUY BUY BUY BUY tickets now",
    "aaaaaaaaaaa",
    "THIS IS A VERY LONG MESSAGE WRITTEN ENTIRELY IN SHOUTING",
])
def test_moderation_blocks_high_confidence_spam(message):
    assert moderation_reason(message) == "spam"



@pytest.mark.asyncio
async def test_chat_rejects_whitespace_only_message():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "chatspace@example.com",
            "password": "SecurePassword123",
        })
        assert signup.status_code == 200

        headers = {
            "Authorization": f"Bearer {signup.json()['token']}"
        }

        response = await client.post(
            "/api/matches/demo/chat",
            json={"text": "     "},
            headers=headers,
        )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_trims_message_whitespace():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "chattrim@example.com",
            "password": "SecurePassword123",
        })
        assert signup.status_code == 200

        headers = {
            "Authorization": f"Bearer {signup.json()['token']}"
        }

        response = await client.post(
            "/api/matches/demo/chat",
            json={"text": "  Hello cricket fans!  "},
            headers=headers,
        )

    assert response.status_code == 200
    assert response.json()["text"] == "Hello cricket fans!"



@pytest.mark.asyncio
async def test_chat_blocks_duplicate_messages_within_five_seconds():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "chatduplicate@example.com",
            "password": "SecurePassword123",
        })
        assert signup.status_code == 200

        headers = {
            "Authorization": f"Bearer {signup.json()['token']}"
        }

        first = await client.post(
            "/api/matches/demo/chat",
            json={"text": "Great match today!"},
            headers=headers,
        )

        duplicate = await client.post(
            "/api/matches/demo/chat",
            json={"text": "great match today!"},
            headers=headers,
        )

    assert first.status_code == 200
    assert duplicate.status_code == 429
    assert "Duplicate message" in duplicate.json()["detail"]



@pytest.mark.asyncio
async def test_chat_blocks_sixth_message_within_ten_seconds():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        signup = await client.post("/api/auth/signup", json={
            "email": "chatratelimit@example.com",
            "password": "SecurePassword123",
        })
        assert signup.status_code == 200

        headers = {
            "Authorization": f"Bearer {signup.json()['token']}"
        }

        responses = []

        for number in range(1, 7):
            response = await client.post(
                "/api/matches/demo/chat",
                json={"text": f"Unique cricket message number {number}"},
                headers=headers,
            )
            responses.append(response)

    assert all(response.status_code == 200 for response in responses[:5])
    assert responses[5].status_code == 429
    assert "Rate limit" in responses[5].json()["detail"]



@pytest.mark.parametrize("extra_type", ["WD", "NB"])
@pytest.mark.asyncio
async def test_wide_and_no_ball_close_current_over_for_predictions(
    setup_db, extra_type
):
    async with setup_db() as db:
        innings = await db.scalar(
            select(Innings).where(
                Innings.match_id == "demo",
                Innings.innings_number == 1,
            )
        )
        assert innings is not None

        # A wide or no-ball does not increase legal balls.
        innings.legal_balls = 0

        db.add(
            Ball(
                match_id="demo",
                innings_id=innings.id,
                seq=1,
                over_number=1,
                ball_number=1,
                total_runs=1,
                extra_runs=1,
                extra_type=extra_type,
                is_legal=False,
            )
        )
        await db.commit()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        signup = await client.post(
            "/api/auth/signup",
            json={
                "email": f"predictor-{extra_type.lower()}@example.com",
                "password": "SecurePassword123",
            },
        )
        assert signup.status_code == 200

        headers = {
            "Authorization": f"Bearer {signup.json()['token']}"
        }

        closed_over = await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "6-10"},
            headers=headers,
        )

        next_over = await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 2, "bucket": "6-10"},
            headers=headers,
        )

    assert closed_over.status_code == 409
    assert next_over.status_code == 200



@pytest.mark.asyncio
async def test_leaderboard_accuracy_excludes_pending_and_void_predictions(setup_db):
    async with setup_db() as db:
        scored_user = User(
            name="Scored Player",
            email="scored-player@example.com",
            password_hash="test-hash",
            role="fan",
        )
        unscored_user = User(
            name="Unscored Player",
            email="unscored-player@example.com",
            password_hash="test-hash",
            role="fan",
        )
        db.add_all([scored_user, unscored_user])
        await db.flush()

        db.add_all([
            # Two scored predictions: one exact (10 points), one nearby (3).
            Prediction(
                user_id=scored_user.id, match_id="demo",
                innings_number=1, over_number=1, bucket="6-10",
                points=10, status="scored",
            ),
            Prediction(
                user_id=scored_user.id, match_id="demo",
                innings_number=1, over_number=2, bucket="0-5",
                points=3, status="scored",
            ),
            # Pending and void predictions must not affect accuracy.
            Prediction(
                user_id=scored_user.id, match_id="demo",
                innings_number=1, over_number=3, bucket="6-10",
                points=0, status="pending",
            ),
            Prediction(
                user_id=scored_user.id, match_id="demo",
                innings_number=1, over_number=4, bucket="11+",
                points=0, status="void",
            ),
            # This user has no scored predictions, so accuracy must be zero.
            Prediction(
                user_id=unscored_user.id, match_id="demo",
                innings_number=1, over_number=5, bucket="0-5",
                points=0, status="pending",
            ),
            Prediction(
                user_id=unscored_user.id, match_id="demo",
                innings_number=1, over_number=6, bucket="11+",
                points=0, status="void",
            ),
        ])
        await db.commit()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/matches/demo/leaderboard")

    assert response.status_code == 200
    leaderboard = response.json()

    assert leaderboard == [
        {
            "rank": 1,
            "name": "Scored Player",
            "points": 13,
            "correct": 1,
            "total": 4,
            "accuracy": 50.0,
        },
        {
            "rank": 2,
            "name": "Unscored Player",
            "points": 0,
            "correct": 0,
            "total": 2,
            "accuracy": 0.0,
        },
    ]


@pytest.mark.asyncio
async def test_leaderboard_returns_404_for_unknown_match():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/matches/unknown/leaderboard")

    assert response.status_code == 404
