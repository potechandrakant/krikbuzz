import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import bootstrap_admin
from app.core.database import Base
from app.core.security import verify_password
from app.models import User


@pytest.mark.asyncio
async def test_provision_admin_creates_then_updates_existing_user(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    monkeypatch.setattr(bootstrap_admin, "SessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    monkeypatch.setattr(bootstrap_admin.settings, "APP_ENV", "production")

    assert await bootstrap_admin.provision_admin("Admin@Example.com", "strong-password-01") is True
    assert await bootstrap_admin.provision_admin("admin@example.com", "strong-password-02") is False

    async with bootstrap_admin.SessionLocal() as session:
        user = await session.scalar(select(User))
        assert user.email == "admin@example.com"
        assert user.role == "admin"
        assert verify_password("strong-password-02", user.password_hash)

    await engine.dispose()


@pytest.mark.asyncio
async def test_provision_admin_rejects_non_production_and_weak_password(monkeypatch):
    monkeypatch.setattr(bootstrap_admin.settings, "APP_ENV", "development")
    with pytest.raises(RuntimeError, match="APP_ENV=production"):
        await bootstrap_admin.provision_admin("admin@example.com", "strong-password-01")

    monkeypatch.setattr(bootstrap_admin.settings, "APP_ENV", "production")
    with pytest.raises(ValueError, match="at least 12"):
        await bootstrap_admin.provision_admin("admin@example.com", "too-short")
