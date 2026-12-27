
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

# Load project root .env
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

async def main():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        print("DATABASE_URL not found!")
        return

    engine = create_async_engine(database_url)

    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text("""
                    SELECT tablename
                    FROM pg_tables
                    WHERE schemaname = 'public'
                    ORDER BY tablename;
                """)
            )

            tables = result.scalars().all()

            print("\nKrikbuzz Live Database Tables:")
            for table in tables:
                print(f"  - {table}")

            print(f"\nTotal tables: {len(tables)}")

    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
