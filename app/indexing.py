import hashlib

from sentence_transformers import SentenceTransformer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Chunk, Piece, Repo
from app.text import tokenize

CODE_BUDGET = 200  # tokens of code per piece (the embedding model reads 256 in total)


MARKDOWN_SUFFIXES = (".md", ".mdx", ".markdown")


def chunk_kind(name: str, file: str = "") -> str:
    if file.lower().endswith(MARKDOWN_SUFFIXES):
        return "docs"
    if name == "module docstring":
        return "docstring"
    if name.startswith("constants: "):
        return "constants"
    return "code"


def search_text_of(file: str, name: str, code: str) -> str:
    return f"File: {file}\nSymbol: {name}\n{code}"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_into_pieces(code: str, tokenizer) -> list[str]:
    """Cut code into pieces on line boundaries, each at most CODE_BUDGET tokens."""
    pieces, current, used = [], [], 0
    for line in code.splitlines():
        size = len(tokenizer.encode(line, add_special_tokens=False)) + 1
        if current and used + size > CODE_BUDGET:
            pieces.append("\n".join(current))
            current, used = [], 0
        current.append(line)
        used += size
    if current:
        pieces.append("\n".join(current))
    return pieces


def _store_chunks(db: Session, repo_id: int, chunks: list[dict], embedder: SentenceTransformer) -> None:
    """Insert chunks with their search words and embedded pieces. Does not commit."""
    rows = []
    for c in chunks:
        text = search_text_of(c["file"], c["name"], c["code"])
        rows.append(
            Chunk(
                repo_id=repo_id,
                file=c["file"],
                name=c["name"],
                kind=chunk_kind(c["name"], c["file"]),
                start_line=c["start"],
                end_line=c["end"],
                code=c["code"],
                search_text=text,
                search_tokens=" ".join(tokenize(text)),
                content_hash=content_hash(text),
            )
        )
    db.add_all(rows)
    db.flush()  # gives every chunk its id

    piece_texts, owners = [], []
    for row in rows:
        if row.kind == "constants":
            continue  # constants are only added as context, never searched
        for piece in split_into_pieces(row.code, embedder.tokenizer):
            piece_texts.append(f"File: {row.file}\nSymbol: {row.name}\n{piece}")
            owners.append(row.id)
    if piece_texts:
        vectors = embedder.encode(piece_texts, batch_size=32, show_progress_bar=False)
        db.add_all([Piece(chunk_id=chunk_id, embedding=vector) for chunk_id, vector in zip(owners, vectors)])


def add_repo(
    db: Session,
    user_id: int,
    repo_name: str,
    chunks: list[dict],
    embedder: SentenceTransformer,
    url: str | None = None,
    commit_sha: str | None = None,
) -> Repo:
    repo = Repo(user_id=user_id, name=repo_name, url=url, commit_sha=commit_sha)
    db.add(repo)
    db.flush()
    _store_chunks(db, repo.id, chunks, embedder)
    db.commit()
    return repo


def refresh_repo(
    db: Session, repo: Repo, chunks: list[dict], embedder: SentenceTransformer, commit_sha: str
) -> dict[str, int]:
    """Bring a stored repo up to date. Only chunks whose text changed are embedded again."""
    existing = db.scalars(select(Chunk).where(Chunk.repo_id == repo.id)).all()
    by_hash: dict[str, list[Chunk]] = {}
    for old in existing:
        if old.content_hash:
            by_hash.setdefault(old.content_hash, []).append(old)

    kept_ids = set()
    new_chunks = []
    unchanged = moved = 0
    for c in chunks:
        h = content_hash(search_text_of(c["file"], c["name"], c["code"]))
        matches = by_hash.get(h)
        if matches:
            old = matches.pop()
            kept_ids.add(old.id)
            if (old.start_line, old.end_line) == (c["start"], c["end"]):
                unchanged += 1
            else:
                old.start_line, old.end_line = c["start"], c["end"]
                moved += 1
        else:
            new_chunks.append(c)

    removed = [old for old in existing if old.id not in kept_ids]
    for old in removed:
        db.delete(old)  # the database deletes the chunk's pieces too (ON DELETE CASCADE)
    _store_chunks(db, repo.id, new_chunks, embedder)
    repo.commit_sha = commit_sha
    db.commit()
    return {"unchanged": unchanged, "moved": moved, "added": len(new_chunks), "removed": len(removed)}