"""Provision or rotate a production administrator from an interactive prompt."""

import argparse
import asyncio
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.models import User


async def provision_admin(email: str, password: str) -> bool:
    """Create an admin, or promote and rotate the password of an existing user.

    Returns True when a user row was created, and False when an existing row was
    promoted or updated. This operation is deliberately unavailable in dev mode.
    """
    if settings.APP_ENV != "production":
        raise RuntimeError("Admin provisioning requires APP_ENV=production")
    if len(password) < 12 or len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be at least 12 characters and at most 72 UTF-8 bytes")

    normalized_email = str(TypeAdapter(EmailStr).validate_python(email)).lower()
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == normalized_email))
        created = user is None
        if created:
            user = User(
                name=normalized_email.split("@", 1)[0],
                email=normalized_email,
                password_hash=hash_password(password),
                role="admin",
            )
            db.add(user)
        else:
            user.role = "admin"
            user.password_hash = hash_password(password)
        await db.commit()
    return created


async def _run(email: str) -> None:
    password = getpass("New admin password (12+ characters): ")
    confirmation = getpass("Confirm admin password: ")
    if password != confirmation:
        raise ValueError("Passwords did not match")
    created = await provision_admin(email, password)
    print(f"Admin account {'created' if created else 'updated'} for {email.lower()}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="Email address for the production admin account")
    args = parser.parse_args()
    try:
        asyncio.run(_run(args.email))
    except (ValueError, RuntimeError, ValidationError) as exc:
        parser.error(str(exc))
    finally:
        asyncio.run(engine.dispose())


if __name__ == "__main__":
    main()
