"""Login sessions: a short access token plus a 7-day refresh token (docs/limits_plan.md, part A).

- The access token (JWT, ACCESS_MINUTES) names its session, and every request checks that the
  session is still active, so logging out or a password reset ends access at once.
- The refresh token is random; only its SHA-256 hash is stored. Each refresh replaces it
  (rotation) and moves the session's expiry 7 days ahead, so regular use keeps you logged in.
- A replaced token used again after GRACE_SECONDS means it was copied: every session of that
  user ends. Within the grace period (two tabs refreshing at once) it is simply rotated again.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import LoginSession

SESSION_DAYS = 7
GRACE_SECONDS = 60


class InvalidRefresh(Exception):
    pass


def _now() -> datetime:
    """The clock, in its own function so tests can move it."""
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token() -> str:
    return secrets.token_urlsafe(32)


def start(db: Session, user_id: int, user_agent: str | None) -> tuple[LoginSession, str]:
    """A new session for a login; returns it and its refresh token. The caller commits."""
    token = _new_token()
    now = _now()
    session = LoginSession(
        user_id=user_id,
        token_hash=_hash(token),
        created_at=now,
        last_used_at=now,
        expires_at=now + timedelta(days=SESSION_DAYS),
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(session)
    db.flush()
    return session, token


def is_active(db: Session, session_id: int, user_id: int) -> bool:
    session = db.get(LoginSession, session_id)
    return (
        session is not None
        and session.user_id == user_id
        and session.revoked_at is None
        and session.expires_at > _now()
    )


def refresh(db: Session, token: str) -> tuple[LoginSession, str]:
    """Swap a refresh token for a new one. Commits. Raises InvalidRefresh."""
    now = _now()
    digest = _hash(token)
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == digest).with_for_update())
    if session is None:
        session = db.scalar(select(LoginSession).where(LoginSession.previous_hash == digest).with_for_update())
        if session is None:
            db.rollback()
            raise InvalidRefresh()
        if session.rotated_at is None or (now - session.rotated_at).total_seconds() > GRACE_SECONDS:
            # An old token came back long after it was replaced: someone has a copy.
            revoke_all(db, session.user_id)
            db.commit()
            raise InvalidRefresh()
    if session.revoked_at is not None or session.expires_at <= now:
        db.rollback()
        raise InvalidRefresh()

    new = _new_token()
    # The token being replaced stays usable for GRACE_SECONDS (normally it is `digest`; in the
    # grace case it is the one another tab just received).
    session.previous_hash = session.token_hash
    session.token_hash = _hash(new)
    session.rotated_at = now
    session.last_used_at = now
    session.expires_at = now + timedelta(days=SESSION_DAYS)
    db.commit()
    return session, new


def end(db: Session, token: str) -> None:
    """Log out: end the session this refresh token belongs to (if any). Commits."""
    digest = _hash(token)
    session = db.scalar(
        select(LoginSession).where((LoginSession.token_hash == digest) | (LoginSession.previous_hash == digest))
    )
    if session is not None and session.revoked_at is None:
        session.revoked_at = _now()
    db.commit()


def revoke_all(db: Session, user_id: int) -> None:
    """End every active session of a user (password reset, stolen token). The caller commits."""
    db.execute(
        update(LoginSession)
        .where(LoginSession.user_id == user_id, LoginSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
