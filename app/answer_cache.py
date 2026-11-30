"""Answer cache in Redis (Step 8.2c).

The key is a hash of the repo id, the repo's indexed commit and the question after trimming,
lowercasing and collapsing spaces. A refresh to a new commit changes the key, so an answer
for old code is never served. Repos with no commit are not cached, errors are never cached,
refusals are (they cost the same tokens). If Redis is down, nothing is cached.
"""

import hashlib
import json
import logging
import re

import redis

from app.cache import get_redis

logger = logging.getLogger("app")

TTL_SECONDS = 24 * 60 * 60


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower())


def cache_key(repo_id: int, commit_sha: str, question: str) -> str:
    raw = f"{repo_id}\n{commit_sha}\n{normalize(question)}"
    return "answer:" + hashlib.sha256(raw.encode()).hexdigest()


def get_cached(repo_id: int, commit_sha: str | None, question: str) -> dict | None:
    """{"answer", "sources", "refused"} for a cached answer, else None."""
    if not commit_sha:
        return None
    try:
        raw = get_redis().get(cache_key(repo_id, commit_sha, question))
    except redis.RedisError:
        logger.warning("answer cache skipped: redis not reachable")
        return None
    return json.loads(raw) if raw else None


def store(repo_id: int, commit_sha: str | None, question: str, answer: str, sources: list[dict], refused: bool) -> None:
    if not commit_sha:
        return
    value = json.dumps({"answer": answer, "sources": sources, "refused": refused})
    try:
        get_redis().set(cache_key(repo_id, commit_sha, question), value, ex=TTL_SECONDS)
    except redis.RedisError:
        logger.warning("answer not cached: redis not reachable")
