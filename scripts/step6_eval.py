import csv
from pathlib import Path

from sentence_transformers import CrossEncoder, SentenceTransformer
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Chunk, Repo, User
from app.search import hybrid_search, keyword_search, keyword_search_idf, vector_search

K = 5
RERANK_DEPTH = 10

embedder = SentenceTransformer("all-MiniLM-L6-v2")
reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", max_length=512)

with Path("data/golden.csv").open(encoding="utf-8-sig", newline="") as f:
    rows = [r for r in csv.DictReader(f) if r["kind"] != "unanswerable"]
q_vectors = embedder.encode([r["question"] for r in rows])

BASE = {
    "vector only": lambda db, r, q, v: vector_search(db, r, v, limit=100),
    "keyword only (ts_rank)": lambda db, r, q, v: keyword_search(db, r, q, limit=100),
    "keyword only (idf)": lambda db, r, q, v: keyword_search_idf(db, r, q, limit=100),
    "hybrid (ts_rank)": lambda db, r, q, v: hybrid_search(db, r, q, v, limit=100),
    "hybrid (ts_rank, max_df 0.5)": lambda db, r, q, v: hybrid_search(db, r, q, v, limit=100, max_df=0.5),
    "hybrid (idf)": lambda db, r, q, v: hybrid_search(db, r, q, v, limit=100, keyword="idf"),
}
RERANK = ["hybrid (ts_rank)", "hybrid (ts_rank, max_df 0.5)", "hybrid (idf)"]

rerank_cache = {}


def rerank(question, ids, texts):
    pool = ids[:RERANK_DEPTH]
    missing = [i for i in pool if (question, i) not in rerank_cache]
    if missing:
        scores = reranker.predict([(question, texts[i]) for i in missing])
        for i, s in zip(missing, scores):
            rerank_cache[(question, i)] = float(s)
    return sorted(pool, key=lambda i: -rerank_cache[(question, i)]) + ids[RERANK_DEPTH:]


results = {name: [] for name in BASE}
results.update({name + " + rerank": [] for name in RERANK})

with SessionLocal() as db:
    repo = db.scalar(
        select(Repo).join(User).where(User.email == "test@example.com", Repo.name == "requests")
    )
    chunks = db.scalars(select(Chunk).where(Chunk.repo_id == repo.id)).all()
    pairs = {c.id: (c.file, c.name) for c in chunks}
    texts = {c.id: c.search_text for c in chunks}

    for row, v in zip(rows, q_vectors):
        q = row["question"]
        for name, fn in BASE.items():
            results[name].append(fn(db, repo.id, q, v))
        for name in RERANK:
            results[name + " + rerank"].append(rerank(q, results[name][-1], texts))
        print(".", end="", flush=True)
print()


def evaluate(rankings):
    hits, recalls, reciprocal, missed = 0, [], [], []
    for row, ids in zip(rows, rankings):
        expected = set(zip(row["expected_path"].split(";"), row["expected_symbol"].split(";")))
        ranked = [pairs[i] for i in ids]
        found = expected & set(ranked[:K])
        hits += bool(found)
        recalls.append(len(found) / len(expected))
        positions = [ranked.index(e) + 1 for e in expected if e in ranked]
        best = min(positions) if positions else None
        reciprocal.append(1 / best if best and best <= 10 else 0)
        if not found:
            missed.append((best or 999, row["id"], row["question"]))
    n = len(rows)
    return hits / n, sum(recalls) / n, sum(reciprocal) / n, missed


print(f"{'':<40} hit@{K}   recall@{K}   MRR@10")
scored = {}
for name, rankings in results.items():
    hit, recall, mrr, missed = evaluate(rankings)
    scored[name] = (hit, recall, mrr, missed)
    print(f"{name:<40} {hit:.2f}   {recall:.2f}       {mrr:.2f}")
print(f"{'Step 5 final pipeline (in memory)':<40} 0.86   0.77       0.74")

best_name = max(scored, key=lambda n: (scored[n][0], scored[n][2]))
print()
print(f"Best variant: {best_name}. Still missed ({len(scored[best_name][3])}):")
for rank, row_id, question in sorted(scored[best_name][3]):
    print(f"  row {row_id} best rank {rank if rank < 999 else '>100'}: {question}")