"""Step 8.2d: latency of /ask uncached vs cached.

Runs the real API in-process (FastAPI TestClient) as test@example.com on psf/requests,
with the real database, model and Redis. Each question is asked twice: the first time is a
miss (the model answers), the second a hit (Redis answers). Spends one model call per question.

    .venv/Scripts/python -m scripts.step8_cache_latency
"""

import csv
import statistics
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import answer_cache
from app.cache import get_redis
from app.db import SessionLocal
from app.main import app, get_current_user, limit_questions
from app.models import Repo, User

N_QUESTIONS = 5
EMAIL = "test@example.com"
REPO_NAME = "psf/requests"


def p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, round(0.95 * len(ordered)) - 1)]


def main() -> None:
    with Path("data/golden.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["kind"] != "unanswerable"][:N_QUESTIONS]

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == EMAIL))
        repo = db.scalar(select(Repo).where(Repo.user_id == user.id, Repo.name == REPO_NAME))
        db.expunge(user)
        repo_id, commit = repo.id, repo.commit_sha

    # Act as this user without a password, and lift the per-minute limit for this run only.
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[limit_questions] = lambda: None
    # Start from a clean cache for these questions, so the first round is a real miss.
    for r in rows:
        get_redis().delete(answer_cache.cache_key(repo_id, commit, r["question"]))

    results = {"MISS": [], "HIT": []}
    with TestClient(app) as client:
        for round_name in ("MISS", "HIT"):
            for r in rows:
                start = time.perf_counter()
                response = client.post("/ask", json={"repo_id": repo_id, "question": r["question"]})
                seconds = time.perf_counter() - start
                assert response.status_code == 200, response.text
                assert response.headers["x-cache"] == round_name, (round_name, response.headers["x-cache"])
                results[round_name].append(seconds)
                print(f"{round_name}  {seconds:7.3f} s  row {r['id']}: {r['question']}")

    print()
    print(f"{N_QUESTIONS} questions on {REPO_NAME} at {commit[:7]}, /ask, in-process")
    for name, values in results.items():
        print(f"{name}: median {statistics.median(values):.3f} s, p95 {p95(values):.3f} s (p95 of {len(values)} = the slowest)")


if __name__ == "__main__":
    main()
