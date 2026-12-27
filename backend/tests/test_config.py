import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_rejects_weak_jwt_secret():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(
            APP_ENV="production",
            DATABASE_URL="postgresql+psycopg://user:password@localhost/krikbuzz",
            POSTGRES_PASSWORD="long-enough-postgres-password",
            JWT_SECRET="development-only-change-me",
        )


def test_production_accepts_explicit_secure_configuration():
    settings = Settings(
        APP_ENV="production",
        DATABASE_URL="postgresql+psycopg://user:password@localhost/krikbuzz",
        POSTGRES_PASSWORD="long-enough-postgres-password",
        JWT_SECRET="a" * 48,
	DEV_ADMIN_EMAIL="",
	DEV_ADMIN_PASSWORD="",
	_env_file=None,
    )
    assert settings.APP_ENV == "production"
