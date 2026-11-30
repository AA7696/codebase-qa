"""Daily token budget per user, counted in Redis (Step 8.3b).

Checked before every model call (cache hits are free and never checked). The count is a
key per user per UTC day that expires after two days. A question is allowed while the
day's total is under the budget, so the last one may go over by one answer.

If Redis is down the count cannot be read, and questions that need the model are refused
(503) rather than spending without counting.
"""

import logging
import math
import os
from datetime import datetime, timedelta, timezone

import redis

from app.cache import get_redis

logger = logging.getLogger("app")

DAILY_TOKENS = int(os.environ.get("DAILY_TOKEN_BUDGET", "25000"))
KEY_SECONDS = 2 * 24 * 60 * 60


class BudgetExceeded(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after


class BudgetUnavailable(Exception):
    pass


def _now() -> datetime:
    """The clock, in its own function so tests can move it."""
    return datetime.now(timezone.utc)


def _key(user_id: int, now: datetime) -> str:
    return f"budget:{user_id}:{now.date().isoformat()}"


def seconds_until_reset(now: datetime) -> int:
    midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    return max(1, math.ceil((midnight - now).total_seconds()))


def used_today(user_id: int) -> int:
    try:
        return int(get_redis().get(_key(user_id, _now())) or 0)
    except redis.RedisError as exc:
        raise BudgetUnavailable() from exc


def check(user_id: int) -> None:
    """Raise BudgetExceeded or BudgetUnavailable if this user may not call the model now."""
    if used_today(user_id) >= DAILY_TOKENS:
        raise BudgetExceeded(seconds_until_reset(_now()))


def spend(user_id: int, usage: dict | None) -> None:
    """Add an answer's tokens to today's count."""
    if not usage:
        return
    tokens = int(usage.get("prompt", 0)) + int(usage.get("completion", 0))
    key = _key(user_id, _now())
    try:
        pipe = get_redis().pipeline()
        pipe.incrby(key, tokens)
        pipe.expire(key, KEY_SECONDS)
        pipe.execute()
    except redis.RedisError:
        logger.warning("budget: %s tokens for user %s not counted, redis not reachable", tokens, user_id)
