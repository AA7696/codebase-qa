"""Create (or update) the shared demo account and queue psf/requests for it (Step 8.3c).

The demo account may ask questions but cannot add, refresh or delete repositories, so
visitors cannot break it. Run it once on the server, with the worker running:

    .venv/Scripts/python -m scripts.create_demo_account demo@example.com

The password comes from DEMO_PASSWORD if set, otherwise it is asked for (not shown).
Running it again resets the password and keeps the account a demo account.
"""

import getpass
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import IndexJob, Repo, User
from app.security import hash_password

DEMO_REPO_URL = "https://github.com/psf/requests"
DEMO_REPO_NAME = "psf/requests"


def create_demo(db: Session, email: str, password: str) -> str:
    """Returns a one-line summary of what was done."""
    email = email.strip().lower()
    if len(password) < 8:
        raise ValueError("Use at least 8 characters for the password.")

    user = db.scalar(select(User).where(User.email == email))
    created = user is None
    if created:
        user = User(email=email, password_hash=hash_password(password), is_demo=True)
        db.add(user)
        db.flush()
    else:
        user.password_hash = hash_password(password)
        user.is_demo = True

    has_repo = db.scalar(select(Repo).where(Repo.user_id == user.id, Repo.name == DEMO_REPO_NAME))
    queued = db.scalar(
        select(IndexJob).where(
            IndexJob.user_id == user.id, IndexJob.url == DEMO_REPO_URL, IndexJob.status.in_(["queued", "running"])
        )
    )
    if not has_repo and not queued:
        db.add(IndexJob(user_id=user.id, url=DEMO_REPO_URL))
    db.commit()

    repo_note = "already has psf/requests" if has_repo else "psf/requests queued for indexing"
    return f"{'Created' if created else 'Updated'} demo account {email}; {repo_note}."


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    password = os.environ.get("DEMO_PASSWORD") or getpass.getpass("Demo account password: ")
    with SessionLocal() as db:
        try:
            print(create_demo(db, sys.argv[1], password))
        except ValueError as exc:
            sys.exit(str(exc))


if __name__ == "__main__":
    main()
