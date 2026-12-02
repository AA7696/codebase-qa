"""Documentation never changes how code ranks (app/search.py, docs/languages_plan.md step L3)."""

import numpy as np

from app.db import SessionLocal
from app.models import Chunk, Piece, Repo, User
from app.search import TOP_K, hybrid_search

DIM = 384


def vector(i: int) -> list[float]:
    v = np.zeros(DIM)
    v[i] = 1.0
    return v.tolist()


def add_chunk(db, repo_id: int, name: str, file: str, kind: str, embedding: list[float]) -> int:
    chunk = Chunk(
        repo_id=repo_id, file=file, name=name, kind=kind, start_line=1, end_line=2,
        code=name, search_text=name, search_tokens="unrelated",
    )
    db.add(chunk)
    db.flush()
    db.add(Piece(chunk_id=chunk.id, embedding=embedding))
    return chunk.id


def test_docs_come_after_the_top_code_and_do_not_reorder_it(client):
    query = vector(0)
    close = (np.array(vector(0)) * 0.9 + np.array(vector(1)) * 0.1).tolist()
    with SessionLocal() as db:
        user = User(email="s@example.com", password_hash="x")
        db.add(user)
        db.flush()
        repo = Repo(user_id=user.id, name="o/r")
        db.add(repo)
        db.flush()
        # The docs chunk matches the question best of all; code chunks get gradually worse.
        docs_id = add_chunk(db, repo.id, "README > Install", "README.md", "docs", query)
        code_ids = []
        for i in range(TOP_K + 2):
            v = (np.array(close) + np.array(vector(2 + i)) * (0.05 * (i + 1))).tolist()
            code_ids.append(add_chunk(db, repo.id, f"f{i}", "a.py", "code", v))
        db.commit()

        ranked = hybrid_search(db, repo.id, "how to install", query, limit=20)

    assert ranked[:TOP_K] == code_ids[:TOP_K]  # the same order as without the docs chunk
    assert ranked[TOP_K] == docs_id  # strong docs come right after the top code
    assert ranked[TOP_K + 1 :] == code_ids[TOP_K:]
