"""Redis, behind one small module (the design doc's rule: one file per external service).

Used for rate limits and the answer cache (Step 8.2). Redis being down must never break
questions: callers treat any RedisError as "no cache, no limit" and carry on.
"""

import logging
import os

import redis
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("app")

REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")

# Short timeouts: if Redis is unreachable, a request waits half a second at most, not 30.
_client = redis.Redis.from_url(
    REDIS_URL, socket_connect_timeout=0.5, socket_timeout=0.5, decode_responses=True
)


def get_redis() -> redis.Redis:
    return _client


def redis_is_up() -> bool:
    try:
        return bool(get_redis().ping())
    except redis.RedisError:
        return False
