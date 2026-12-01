"""Retrieval evaluation for CI (Step 8.6b). Exits with code 1 if scores drop below the gate.

Indexes psf/requests at the commit the golden set was written against, using the app's own
chunker, embedder and indexing code, then runs the service's hybrid search over the
answerable golden questions. No model calls, so no OpenAI key or tokens are needed.

    DATABASE_URL=... python -m scripts.eval_ci

The database must be migrated (alembic upgrade head). Running it again reuses the index.
"""

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import select

from app.chunker import chunk_repo
from app.db import SessionLocal
from app.embedding import get_embedder
from app.indexing import add_repo
from app.models import Chunk, Repo, User
from app.search import hybrid_search

REPO_URL = "https://github.com/psf/requests"
REPO_NAME = "psf/requests"
COMMIT = "3c7baaa05ab4aa49cc819ce3a819d260de19c157"  # the commit data/golden.csv was written against
EVAL_EMAIL = "ci-eval@example.com"
GOLDEN = Path("data/golden.csv")
THRESHOLDS = Path("eval_thresholds.json")
K = 5


def checkout(dest: Path) -> None:
    """Fetch exactly COMMIT (shallow), without the rest of the history."""
    run = lambda *args: subprocess.run(["git", *args], cwd=dest, check=True, capture_output=True, timeout=300)
    run("init", "-q")
    run("remote", "add", "origin", REPO_URL)
    run("fetch", "-q", "--depth", "1", "origin", COMMIT)
    run("checkout", "-q", "FETCH_HEAD")


def indexed_repo(db) -> Repo:
    user = db.scalar(select(User).where(User.email == EVAL_EMAIL))
    if user is None:
        user = User(email=EVAL_EMAIL, password_hash="not-a-login")
        db.add(user)
        db.flush()
    repo = db.scalar(select(Repo).where(Repo.user_id == user.id, Repo.name == REPO_NAME, Repo.commit_sha == COMMIT))
    if repo is not None:
        print(f"Reusing the index of {REPO_NAME} at {COMMIT[:7]}")
        return repo
    with tempfile.TemporaryDirectory(prefix="eval-") as tmp:
        checkout(Path(tmp))
        chunks, _skipped = chunk_repo(Path(tmp))
    print(f"Indexing {REPO_NAME} at {COMMIT[:7]}: {len(chunks)} chunks")
    repo = add_repo(db, user.id, REPO_NAME, chunks, get_embedder(), url=REPO_URL, commit_sha=COMMIT)
    db.commit()
    return repo


def evaluate(db, repo: Repo, rows: list[dict]) -> dict:
    """hit@5, recall@5 and MRR@10, scored exactly as scripts/step6_eval.py does."""
    pairs = {c.id: (c.file, c.name) for c in db.scalars(select(Chunk).where(Chunk.repo_id == repo.id))}
    vectors = get_embedder().encode([r["question"] for r in rows])
    hits, recalls, reciprocal, missed = 0, [], [], []
    for row, vector in zip(rows, vectors):
        expected = set(zip(row["expected_path"].split(";"), row["expected_symbol"].split(";")))
        ranked = [pairs[i] for i in hybrid_search(db, repo.id, row["question"], vector, limit=100)]
        found = expected & set(ranked[:K])
        hits += bool(found)
        recalls.append(len(found) / len(expected))
        positions = [ranked.index(e) + 1 for e in expected if e in ranked]
        best = min(positions) if positions else None
        reciprocal.append(1 / best if best and best <= 10 else 0)
        if not found:
            missed.append((best or 999, row["id"], row["question"]))
    n = len(rows)
    return {"hit_at_5": hits / n, "recall_at_5": sum(recalls) / n, "mrr_at_10": sum(reciprocal) / n, "missed": missed, "n": n}


def main() -> int:
    with GOLDEN.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["kind"] != "unanswerable"]
    gate = json.loads(THRESHOLDS.read_text(encoding="utf-8"))

    with SessionLocal() as db:
        scores = evaluate(db, indexed_repo(db), rows)

    print(f"\n{scores['n']} answerable questions, top {K}")
    print(f"hit@5     {scores['hit_at_5']:.3f}   (gate {gate['hit_at_5']:.2f})")
    print(f"recall@5  {scores['recall_at_5']:.3f}   (gate {gate['recall_at_5']:.2f})")
    print(f"MRR@10    {scores['mrr_at_10']:.3f}")
    print(f"Missed ({len(scores['missed'])}):")
    for rank, row_id, question in sorted(scores["missed"]):
        print(f"  row {row_id}, best rank {rank if rank < 999 else '>100'}: {question}")

    failed = [m for m in ("hit_at_5", "recall_at_5") if round(scores[m], 3) < gate[m]]
    if failed:
        print(f"\nFAIL: below the gate on {', '.join(failed)}")
        return 1
    print("\nPASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
