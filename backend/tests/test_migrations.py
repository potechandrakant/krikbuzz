from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.core.database import Base


BACKEND_ROOT = Path(__file__).resolve().parents[1]
APPLICATION_TABLES = {
    "balls",
    "chat_messages",
    "commentary",
    "innings",
    "matches",
    "players",
    "predictions",
    "users",
}


def upgrade_database(database_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    command.upgrade(config, "head")


def test_initial_migration_creates_schema_in_empty_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    database_url = f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}"

    upgrade_database(database_url, monkeypatch)

    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert APPLICATION_TABLES.issubset(tables)
        assert "alembic_version" in tables
        assert inspect(engine).get_check_constraints("innings")
    finally:
        engine.dispose()


def test_initial_migration_marks_complete_existing_schema_without_losing_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    database_url = f"sqlite:///{(tmp_path / 'existing.db').as_posix()}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, name, email, password_hash, role, created_at, updated_at) "
                "VALUES ('existing-user', 'Existing Fan', 'existing@example.com', 'hashed', "
                "'fan', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        )
    engine.dispose()

    upgrade_database(database_url, monkeypatch)

    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT id FROM users WHERE email = 'existing@example.com'")
            ).scalar_one() == "existing-user"
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    finally:
        engine.dispose()


def test_initial_migration_refuses_partial_schema_without_deleting_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    database_url = f"sqlite:///{(tmp_path / 'partial.db').as_posix()}"
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id VARCHAR PRIMARY KEY, email VARCHAR NOT NULL)"))
        connection.execute(text("INSERT INTO users (id, email) VALUES ('keep', 'keep@example.com')"))
    engine.dispose()

    with pytest.raises(RuntimeError, match="partial Krikbuzz schema"):
        upgrade_database(database_url, monkeypatch)

    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT id FROM users")).scalar_one() == "keep"
            assert connection.execute(text("SELECT version_num FROM alembic_version")).first() is None
    finally:
        engine.dispose()
