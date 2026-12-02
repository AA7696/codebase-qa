import math
from functools import reduce
from operator import add

from sqlalchemy import case, func, literal_column, select
from sqlalchemy.orm import Session

from app.models import Chunk, Piece
from app.text import STOPWORDS, tokenize

RRF_K = 60


def vector_search(db: Session, repo_id: int, query_vector, limit: int = 50) -> list[int]:
    """Chunk ids of one repo, best first. A chunk scores as its best-matching piece."""
    distance = Piece.embedding.cosine_distance([float(x) for x in query_vector])
    best = func.min(distance).label("dist")
    stmt = (
        select(Piece.chunk_id, best)
        .join(Chunk, Chunk.id == Piece.chunk_id)
        .where(Chunk.repo_id == repo_id)
        .group_by(Piece.chunk_id)
        .order_by(best)
        .limit(limit)
    )
    return [chunk_id for chunk_id, _ in db.execute(stmt)]


def query_terms(question: str) -> list[str]:
    """Search words from a question: lowercase, no stopwords, no duplicates."""
    terms = []
    for token in tokenize(question):
        if token not in STOPWORDS and token not in terms:
            terms.append(token)
    return terms


def _tsquery(text: str):
    return func.to_tsquery(literal_column("'simple'::regconfig"), text)


def _matches(term: str):
    return Chunk.search_vector.op("@@")(_tsquery(term))


def _searchable(repo_id: int):
    """Chunks that take part in keyword search: this repo, without constants chunks."""
    return (Chunk.repo_id == repo_id, Chunk.kind != "constants")


def chunk_count(db: Session, repo_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Chunk).where(*_searchable(repo_id)))


def term_doc_count(db: Session, repo_id: int, term: str) -> int:
    """How many searchable chunks of the repo contain this word."""
    return db.scalar(
        select(func.count()).select_from(Chunk).where(*_searchable(repo_id), _matches(term))
    )


def keyword_search(
    db: Session, repo_id: int, question: str, limit: int = 50, max_df: float | None = None
) -> list[int]:
    """Chunks containing any search word, best ts_rank first.
    With max_df, words found in more than that share of the chunks are ignored."""
    terms = query_terms(question)
    if max_df is not None and terms:
        total = chunk_count(db, repo_id)
        terms = [t for t in terms if term_doc_count(db, repo_id, t) <= max_df * total]
    if not terms:
        return []
    query = _tsquery(" | ".join(terms))
    rank = func.ts_rank(Chunk.search_vector, query).label("rank")
    stmt = (
        select(Chunk.id, rank)
        .where(*_searchable(repo_id), Chunk.search_vector.op("@@")(query))
        .order_by(rank.desc(), Chunk.id)
        .limit(limit)
    )
    return [chunk_id for chunk_id, _ in db.execute(stmt)]


def keyword_search_idf(db: Session, repo_id: int, question: str, limit: int = 50) -> list[int]:
    """Each search word counts once, weighted by how rare it is (BM25's idf)."""
    terms = query_terms(question)
    total = chunk_count(db, repo_id)
    weighted = []
    for term in terms:
        df = term_doc_count(db, repo_id, term)
        if df:
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            weighted.append(case((_matches(term), idf), else_=0.0))
    if not weighted:
        return []
    score = reduce(add, weighted).label("score")
    stmt = (
        select(Chunk.id, score)
        .where(*_searchable(repo_id))
        .order_by(score.desc(), Chunk.id)
        .limit(limit)
    )
    return [chunk_id for chunk_id, s in db.execute(stmt) if s > 0]


# Documentation (README and Markdown, kind "docs") never changes how code ranks: code is ranked
# on its own, and a docs chunk that ranks among the first TOP_K of everything comes right after
# the first TOP_K code chunks. With docs competing for places, psf/requests lost 2 of 57
# questions (hit@5 0.93 -> 0.895; docs/languages_plan.md, L3). The answer step adds the best
# such docs chunk as extra context (app/rag_db.py).
TOP_K = 5


def _fuse(lists: list[list[int]]) -> list[int]:
    """Reciprocal rank fusion of ranked id lists."""
    fused: dict[int, float] = {}
    for ids in lists:
        for rank, chunk_id in enumerate(ids, start=1):
            fused[chunk_id] = fused.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    return sorted(fused, key=lambda c: -fused[c])


def hybrid_search(
    db: Session,
    repo_id: int,
    question: str,
    query_vector,
    limit: int = 50,
    max_df: float | None = None,
    keyword: str = "rank",
) -> list[int]:
    """Vector and keyword results merged with reciprocal rank fusion: the first TOP_K code chunks,
    then any documentation chunk that ranked among the first TOP_K overall, then the rest."""
    if keyword == "idf":
        keyword_ids = keyword_search_idf(db, repo_id, question, limit=100)
    else:
        keyword_ids = keyword_search(db, repo_id, question, limit=100, max_df=max_df)
    lists = [vector_search(db, repo_id, query_vector, limit=100), keyword_ids]
    candidates = {c for ids in lists for c in ids}
    docs = set(db.scalars(select(Chunk.id).where(Chunk.id.in_(candidates), Chunk.kind == "docs"))) if candidates else set()
    code = _fuse([[c for c in ids if c not in docs] for ids in lists])
    strong_docs = [c for c in _fuse(lists)[:TOP_K] if c in docs]
    other_docs = [c for c in _fuse(lists) if c in docs and c not in strong_docs]
    return (code[:TOP_K] + strong_docs + code[TOP_K:] + other_docs)[:limit]
