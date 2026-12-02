"""One-time codes sent by email, for sign-up and password reset.

1. new_code: a 6-digit code, stored only as an HMAC hash, valid for CODE_MINUTES.
2. check_code: a right code returns a short-lived token (JWT) proving the email was verified.
3. use_token: the token works once, for its own purpose only.

One row per (email, purpose) in email_codes holds the current code, its wrong tries, how many
codes were sent today and the id of the one token that may still be used.
"""

import hashlib
import hmac
import math
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import EmailCode
from app.security import JWT_ALGORITHM, JWT_SECRET

PURPOSES = ("signup", "reset")
CODE_MINUTES = 10
MAX_TRIES = 5
RESEND_SECONDS = 60
CODES_PER_DAY = 5  # per email and purpose, per UTC day
TOKEN_MINUTES = 15


class TooSoon(Exception):
    def __init__(self, wait: int):
        self.wait = wait


class DailyLimit(Exception):
    pass


class NoValidCode(Exception):
    """No code, or it expired, was used, or ran out of tries."""


class WrongCode(Exception):
    def __init__(self, tries_left: int):
        self.tries_left = tries_left


class InvalidToken(Exception):
    pass


def _now() -> datetime:
    """The clock, in its own function so tests can move it."""
    return datetime.now(timezone.utc)


def _hash(email: str, purpose: str, code: str) -> str:
    message = f"{purpose}:{email}:{code}".encode()
    return hmac.new(JWT_SECRET.encode(), message, hashlib.sha256).hexdigest()


def _row(db: Session, email: str, purpose: str) -> EmailCode | None:
    return db.scalar(
        select(EmailCode).where(EmailCode.email == email, EmailCode.purpose == purpose).with_for_update()
    )


def new_code(db: Session, email: str, purpose: str, send: Callable[[str], None]) -> None:
    """Make a new code (replacing any earlier one and its token) and pass it to send().
    Saved only if send() succeeds, so a failed email does not count toward the limits."""
    now = _now()
    row = _row(db, email, purpose)
    if row is None:
        row = EmailCode(email=email, purpose=purpose, tries=0, sent_count=0)
        db.add(row)
    elif row.last_sent_at is not None:
        waited = (now - row.last_sent_at).total_seconds()
        if waited < RESEND_SECONDS:
            db.rollback()
            raise TooSoon(max(1, math.ceil(RESEND_SECONDS - waited)))
        if row.last_sent_at.astimezone(timezone.utc).date() != now.date():
            row.sent_count = 0
    if row.sent_count >= CODES_PER_DAY:
        db.rollback()
        raise DailyLimit()

    code = f"{secrets.randbelow(1_000_000):06d}"
    row.code_hash = _hash(email, purpose, code)
    row.expires_at = now + timedelta(minutes=CODE_MINUTES)
    row.tries = 0
    row.sent_count += 1
    row.last_sent_at = now
    row.token_id = None
    try:
        db.flush()  # two first requests at once: the second fails here, before sending anything
    except IntegrityError:
        db.rollback()
        raise TooSoon(RESEND_SECONDS)
    try:
        send(code)
    except Exception:
        db.rollback()
        raise
    db.commit()


def check_code(db: Session, email: str, purpose: str, code: str) -> str:
    """A right code returns a token for this email and purpose; the code is then used up."""
    now = _now()
    row = _row(db, email, purpose)
    if row is None or row.code_hash is None or row.expires_at <= now:
        db.rollback()
        raise NoValidCode()
    if not hmac.compare_digest(row.code_hash, _hash(email, purpose, code)):
        row.tries += 1
        if row.tries >= MAX_TRIES:
            row.code_hash = None
        tries_left = MAX_TRIES - row.tries
        db.commit()
        raise WrongCode(tries_left)
    row.code_hash = None
    row.token_id = secrets.token_hex(16)
    token_id = row.token_id
    db.commit()
    expires = now + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode(
        {"purpose": purpose, "email": email, "jti": token_id, "exp": expires},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def use_token(db: Session, token: str, purpose: str) -> str:
    """Returns the verified email and marks the token used. The caller commits, together
    with its own change (the new account or the new password)."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.InvalidTokenError:
        raise InvalidToken()
    email, token_id = payload.get("email"), payload.get("jti")
    if payload.get("purpose") != purpose or not isinstance(email, str) or not token_id:
        raise InvalidToken()
    row = _row(db, email, purpose)
    if row is None or row.token_id != token_id:
        db.rollback()
        raise InvalidToken()
    row.token_id = None
    return email
