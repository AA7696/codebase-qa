"""Rate limits in Redis (Step 8.2b): a fixed one-minute window per user or per IP.

If Redis is down, nothing is limited and a warning is logged: questions keep working.
"""

import ipaddress
import logging
import math
import os
import time

import redis
from fastapi import Request

from app.cache import get_redis

logger = logging.getLogger("app")

WINDOW_SECONDS = 60
QUESTIONS_PER_MINUTE = 10  # per user, /ask and /ask/stream together
AUTH_ATTEMPTS_PER_MINUTE = 5  # per IP, /login
# Per IP, the six sign-up and password-reset steps together. Looser than login, so one typo
# and a new code do not lock a person out; codes have their own limits (app/email_codes.py).
CODE_ATTEMPTS_PER_MINUTE = 10
# Per IP: silent session renewals by the web app (each tab about every 15 minutes).
REFRESHES_PER_MINUTE = 30

# Who may tell us the visitor's IP in X-Forwarded-For: the Next.js server. Localhost by
# default; in Docker (Step 8.5) this becomes the Docker network's range.
TRUSTED_PROXIES = [
    ipaddress.ip_network(part.strip(), strict=False)
    for part in os.environ.get("TRUSTED_PROXIES", "127.0.0.1/32,::1/128").split(",")
    if part.strip()
]


def _is_trusted(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in TRUSTED_PROXIES)


def client_ip(request: Request) -> str:
    """The visitor's IP. X-Forwarded-For is believed only from a trusted proxy, else anyone could fake it."""
    peer = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and _is_trusted(peer):
        # The Next.js server sends exactly one address; if a chain arrives, the last entry is
        # the one added by the closest proxy, so it is the hardest to fake.
        return forwarded.split(",")[-1].strip()
    return peer


def _now() -> float:
    """The clock, in its own function so tests can freeze it."""
    return time.time()


def seconds_until_allowed(scope: str, identity: str, limit: int) -> int | None:
    """Count one attempt. Returns None if allowed, or how many seconds to wait if over the limit."""
    now = _now()
    window = int(now // WINDOW_SECONDS)
    key = f"rl:{scope}:{identity}:{window}"
    try:
        pipe = get_redis().pipeline()
        pipe.incr(key)
        pipe.expire(key, WINDOW_SECONDS + 5)
        count, _ = pipe.execute()
    except redis.RedisError:
        logger.warning("rate limit skipped: redis not reachable")
        return None
    if count <= limit:
        return None
    return max(1, math.ceil((window + 1) * WINDOW_SECONDS - now))
