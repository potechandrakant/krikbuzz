
import asyncio
import os

from pathlib import Path
from dotenv import load_dotenv

# Project root is one directory above backend
PROJECT_ROOT = Path(__file__).resolve().parent.parent

ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE, override=True)

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

load_dotenv()

async def test_connection():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is missing from .env")

    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
    )

    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text("""
                    SELECT
                        current_database(),
                        current_user,
                        version()
                """)
            )

            database, user, version = result.fetchone()

            print("PostgreSQL connection successful!")
            print("Database:", database)
            print("User:", user)
            print("Version:", version)

    except Exception as error:
        print("Database connection failed!")
        print(type(error).__name__, str(error))

        raise

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(test_connection())
