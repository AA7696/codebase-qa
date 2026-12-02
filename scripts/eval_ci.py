"""Retrieval evaluation for CI (Step 8.6b). Exits with code 1 if scores drop below the gate.

Indexes a repository at the commit its golden set was written against, using the app's own
chunker, embedder and indexing code, then runs the service's hybrid search over the
answerable golden questions. No model calls, so no OpenAI key or tokens are needed.

    DATABASE_URL=... python -m scripts.eval_ci                  # psf/requests (Python)
    DATABASE_URL=... python -m scripts.eval_ci --set express    # expressjs/express (JavaScript)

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

# Each set: the repository, the commit its golden questions were written against, the questions.
SETS = {
    "requests": {
        "url": "https://github.com/psf/requests",
        "name": "psf/requests",
        "commit": "3c7baaa05ab4aa49cc819ce3a819d260de19c157",
        "golden": Path("data/golden.csv"),
    },
    "express": {  # docs/languages_plan.md, step L4
        "url": "https://github.com/expressjs/express",
        "name": "expressjs/express",
        "commit": "43fca52d28a422c8be48fd489cbd4f2d6152bab6",
        "golden": Path("data/golden_express.csv"),
    },
}
EVAL_EMAIL = "ci-eval@example.com"
THRESHOLDS = Path("eval_thresholds.json")
K = 5


def checkout(dest: Path, url: str, commit: str) -> None:
    """Fetch exactly one commit (shallow), without the rest of the history."""
    run = lambda *args: subprocess.run(["git", *args], cwd=dest, check=True, capture_output=True, timeout=300)
    run("init", "-q")
    run("remote", "add", "origin", url)
    run("fetch", "-q", "--depth", "1", "origin", commit)
    run("checkout", "-q", "FETCH_HEAD")


def indexed_repo(db, spec: dict) -> Repo:
    user = db.scalar(select(User).where(User.email == EVAL_EMAIL))
    if user is None:
        user = User(email=EVAL_EMAIL, password_hash="not-a-login")
        db.add(user)
        db.flush()
    name, commit = spec["name"], spec["commit"]
    repo = db.scalar(select(Repo).where(Repo.user_id == user.id, Repo.name == name, Repo.commit_sha == commit))
    if repo is not None:
        print(f"Reusing the index of {name} at {commit[:7]}")
        return repo
    with tempfile.TemporaryDirectory(prefix="eval-") as tmp:
        checkout(Path(tmp), spec["url"], commit)
        chunks, _skipped = chunk_repo(Path(tmp))
    print(f"Indexing {name} at {commit[:7]}: {len(chunks)} chunks")
    repo = add_repo(db, user.id, name, chunks, get_embedder(), url=spec["url"], commit_sha=commit)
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
    set_name = sys.argv[sys.argv.index("--set") + 1] if "--set" in sys.argv else "requests"
    spec = SETS[set_name]
    with spec["golden"].open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["kind"] != "unanswerable"]
    gate = json.loads(THRESHOLDS.read_text(encoding="utf-8"))[set_name]

    with SessionLocal() as db:
        scores = evaluate(db, indexed_repo(db, spec), rows)

    print(f"\n{spec['name']}: {scores['n']} answerable questions, top {K}")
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
