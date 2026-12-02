import ast
import os
import re
from collections.abc import Iterator

from dotenv import load_dotenv
from openai import OpenAI
from app.embedding import get_embedder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Chunk
from app.search import hybrid_search

load_dotenv()
client = OpenAI()
llm_model = os.environ["OPENAI_MODEL"]
embedder = get_embedder()
K = 5
MAX_CONST_LINES = 20
MAX_EXTRA = 3

SYSTEM_PROMPT = (
    "You answer questions about a code repository. "
    "Use ONLY the numbered code chunks you are given. "
    "After each claim, cite the chunk number like [1]. "
    "If the chunks do not contain the answer, say exactly: "
    "\"I don't know based on the retrieved code.\" Do not guess."
)


def refused(text: str) -> bool:
    return "i don't know based on the retrieved code" in text.lower().replace("\u2019", "'")


def constants_mentioned(db: Session, repo_id: int, chunks: list[Chunk]) -> list[Chunk]:
    """Constants (like HOOKS) that the retrieved code mentions, as extra context."""
    const_chunks = db.scalars(
        select(Chunk).where(Chunk.repo_id == repo_id, Chunk.kind == "constants")
    ).all()
    const_of = {}
    for c in const_chunks:
        if c.end_line - c.start_line + 1 > MAX_CONST_LINES:
            continue
        # Only the Python chunker makes "constants" chunks; the guards keep it that way.
        if not c.file.endswith(".py"):
            continue
        try:
            body = ast.parse(c.code).body
        except SyntaxError:
            continue
        for node in body:
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            if isinstance(target, ast.Name) and target.id.isupper():
                const_of.setdefault(target.id, c)
    extras = []
    for chunk in chunks:
        for word in dict.fromkeys(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", chunk.code)):
            c = const_of.get(word)
            if c is not None and c not in extras:
                extras.append(c)
    return extras[:MAX_EXTRA]


def build_prompt(question: str, items: list[Chunk]) -> str:
    parts = []
    for number, c in enumerate(items, start=1):
        header = f"[{number}] {c.file} lines {c.start_line}-{c.end_line} ({c.name})"
        parts.append(header + "\n" + c.code)
    return "Code chunks:\n\n" + "\n\n".join(parts) + f"\n\nQuestion: {question}"


def prepare_answer(db: Session, repo_id: int, question: str) -> tuple[list[dict], list[dict]]:
    """All the database work: retrieve chunks and build the model messages and the sources list."""
    query_vector = embedder.encode(question)
    # K code chunks, then (when documentation ranked among the best) one docs chunk as context.
    ids = hybrid_search(db, repo_id, question, query_vector, limit=K + 1)
    by_id = {c.id: c for c in db.scalars(select(Chunk).where(Chunk.id.in_(ids)))}
    top = [by_id[i] for i in ids[:K]]
    docs = [by_id[i] for i in ids[K:] if by_id[i].kind == "docs"][:1]
    items = top + constants_mentioned(db, repo_id, top) + docs

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_prompt(question, items)},
    ]
    sources = [
        {"file": c.file, "name": c.name, "start": c.start_line, "end": c.end_line,
         "via": "search" if i < len(top) else "context"}
        for i, c in enumerate(items)
    ]
    return messages, sources


def _usage(usage) -> dict | None:
    """{"prompt", "completion"} token counts from an OpenAI usage object, if there is one."""
    if usage is None:
        return None
    return {"prompt": usage.prompt_tokens, "completion": usage.completion_tokens}


def complete_answer(messages: list[dict]) -> tuple[str, dict | None]:
    """The model's whole answer and its token usage. Does not use the database."""
    response = client.chat.completions.create(model=llm_model, messages=messages)
    return response.choices[0].message.content, _usage(response.usage)


def answer_question(db: Session, repo_id: int, question: str) -> dict:
    messages, sources = prepare_answer(db, repo_id, question)
    answer, usage = complete_answer(messages)
    return {"answer": answer, "sources": sources, "usage": usage}


def stream_answer(messages: list[dict], usage: dict | None = None) -> Iterator[str]:
    """Pieces of the answer text as the model writes them. Does not use the database.

    If a dict is passed as `usage`, it receives the token counts from the stream's last event.
    """
    stream = client.chat.completions.create(
        model=llm_model, messages=messages, stream=True, stream_options={"include_usage": True}
    )
    for chunk in stream:
        if usage is not None and chunk.usage is not None:
            usage.update(_usage(chunk.usage))
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content