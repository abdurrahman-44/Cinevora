"""Create the first super administrator without putting a password in shell history."""

import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import select

from app.accounts.models import Role, User, ViewerProfile
from app.accounts.schemas import RegisterInput
from app.accounts.security import hash_secret
from app.db import SessionLocal


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    password = getpass("New administrator password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")
    try:
        data = RegisterInput(email=args.email, display_name=args.name, password=password)
    except ValidationError:
        parser.error("Invalid email, name, or password; use a password of 12–128 characters")
    with SessionLocal() as db:
        if not db.get(Role, "super_administrator"):
            parser.error("Run database migrations first")
        if db.scalar(select(User.id).where(User.email == str(data.email).casefold())):
            parser.error("Account already exists; this command never changes existing accounts")
        user = User(
            email=str(data.email).casefold(),
            password_hash=hash_secret(password),
            role_key="super_administrator",
        )
        db.add(user)
        db.flush()
        db.add(ViewerProfile(user_id=user.id, display_name=data.display_name))
        db.commit()
    print("Super administrator created")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
