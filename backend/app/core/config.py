from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    APP_ENV: Literal["development", "test", "production"] = "development"
    DATABASE_URL: str = "sqlite+aiosqlite:///./krikbuzz.db"
    POSTGRES_PASSWORD: str = ""
    JWT_SECRET: str = "development-only-change-me"
    JWT_ALGORITHM: str = "HS256"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    REDIS_URL: str = "redis://localhost:6379/0"
    DEV_ADMIN_EMAIL: str | None = None
    DEV_ADMIN_PASSWORD: str | None = None

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.APP_ENV == "production":
            if len(self.JWT_SECRET.encode("utf-8")) < 32 or self.JWT_SECRET.startswith("replace-"):
                raise ValueError("Production requires a randomly generated JWT_SECRET of at least 32 bytes")
            if self.DATABASE_URL.startswith("sqlite"):
                raise ValueError("Production requires PostgreSQL; SQLite is development-only")
            if len(self.POSTGRES_PASSWORD.encode("utf-8")) < 16 or self.POSTGRES_PASSWORD.startswith("replace-"):
                raise ValueError("Production requires a non-placeholder PostgreSQL password of at least 16 bytes")
            if self.DEV_ADMIN_EMAIL or self.DEV_ADMIN_PASSWORD:
                raise ValueError("Development admin seeding must not be enabled in production")
        return self


settings = Settings()

