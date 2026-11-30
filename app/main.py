import hmac
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi.responses import StreamingResponse
from app.webhooks import router as webhook_router

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from app.models import Chunk, IndexJob, Repo, User

from app.repos import MAX_REPOS_PER_USER, parse_github_url

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import answer_cache, budget
from app.cache import redis_is_up
from app.ratelimit import (
    AUTH_ATTEMPTS_PER_MINUTE,
    QUESTIONS_PER_MINUTE,
    client_ip,
    seconds_until_allowed,
)
from app.db import get_db
from app.models import Repo, User
from app.rag_db import complete_answer, prepare_answer, refused, stream_answer
from app.request_log import RequestLogMiddleware, add_fields, setup_logging
from app.security import (
    DUMMY_HASH,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    if redis_is_up():
        logger.info("redis: connected")
    else:
        logger.warning("redis: not reachable; questions work without the cache and rate limits")
    yield


setup_logging()
app = FastAPI(title="Codebase Q&A", lifespan=lifespan)
app.add_middleware(RequestLogMiddleware)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

app.include_router(webhook_router)

logger = logging.getLogger("app")


def log_tokens(endpoint: str, repo_id: int, usage: dict | None) -> None:
    """Put the answer's token counts on the request's log line."""
    if usage:
        add_fields(prompt_tokens=usage["prompt"], completion_tokens=usage["completion"])
    else:
        logger.warning("%s: the model reported no token usage (repo %s)", endpoint, repo_id)


def ms_since(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


def require_budget(user: User) -> None:
    """Before a model call: 429 if today's token budget is used up, 503 if it cannot be checked."""
    try:
        budget.check(user.id)
    except budget.BudgetExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You have used today's question budget. It resets at 00:00 UTC.",
            headers={"Retry-After": str(exc.retry_after)},
        )
    except budget.BudgetUnavailable:
        logger.warning("budget: redis not reachable, refusing a question that needs the model")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Questions are paused for a moment. Try again shortly.",
        )


def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


class AskRequest(BaseModel):
    repo_id: int
    question: str = Field(min_length=1, max_length=1000)


class Source(BaseModel):
    file: str
    name: str
    start: int
    end: int
    via: str


class AskResponse(BaseModel):
    answer: str
    refused: bool
    sources: list[Source]


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    invite_code: str = Field(default="", max_length=200)


class UserOut(BaseModel):
    id: int
    email: str
    is_demo: bool = False


class RepoOut(BaseModel):
    id: int
    name: str
    url: str | None
    commit_sha: str | None
    chunk_count: int
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    user_id = decode_access_token(token)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    add_fields(user_id=user.id)
    return user


def no_demo_changes(user: User = Depends(get_current_user)) -> None:
    """The shared demo account may ask questions but not change repositories."""
    if user.is_demo:
        raise HTTPException(status_code=403, detail="The demo account cannot change repositories.")


def limit_questions(user: User = Depends(get_current_user)) -> None:
    """At most QUESTIONS_PER_MINUTE questions per user, /ask and /ask/stream together."""
    wait = seconds_until_allowed("ask", str(user.id), QUESTIONS_PER_MINUTE)
    if wait is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many questions in a short time. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )


def limit_auth_attempts(request: Request) -> None:
    """At most AUTH_ATTEMPTS_PER_MINUTE login or sign-up attempts per visitor IP."""
    wait = seconds_until_allowed("auth", client_ip(request), AUTH_ATTEMPTS_PER_MINUTE)
    if wait is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many attempts. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )


@app.get("/health")
def health():
    # The API works without Redis (no cache, no rate limits), so status stays "ok" either way.
    return {"status": "ok", "redis": "up" if redis_is_up() else "down"}


@app.post(
    "/signup",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_auth_attempts)],
)
def signup(body: SignupRequest, db: Session = Depends(get_db)):
    # Sign-up is by invitation (Step 8.3c). With no INVITE_CODE configured it is closed, so
    # forgetting the setting on a server can never open it to everyone.
    invite_code = os.environ.get("INVITE_CODE", "")
    if not invite_code:
        raise HTTPException(status_code=403, detail="Sign-up is closed.")
    if not hmac.compare_digest(body.invite_code.strip().encode(), invite_code.encode()):
        raise HTTPException(status_code=403, detail="That invite code is not valid.")
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")
    db.refresh(user)
    return UserOut(id=user.id, email=user.email, is_demo=user.is_demo)


@app.post("/login", response_model=TokenOut, dependencies=[Depends(limit_auth_attempts)])
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.strip().lower()))
    ok = verify_password(form.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenOut(access_token=create_access_token(user.id), token_type="bearer")


@app.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut(id=user.id, email=user.email, is_demo=user.is_demo)


@app.get("/repos", response_model=list[RepoOut])
def list_repos(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    chunk_counts = (
        select(Chunk.repo_id, func.count().label("n")).group_by(Chunk.repo_id).subquery()
    )
    rows = db.execute(
        select(Repo, func.coalesce(chunk_counts.c.n, 0))
        .outerjoin(chunk_counts, chunk_counts.c.repo_id == Repo.id)
        .where(Repo.user_id == user.id)
        .order_by(Repo.id)
    ).all()
    return [
        RepoOut(
            id=r.id, name=r.name, url=r.url, commit_sha=r.commit_sha,
            chunk_count=n, created_at=r.created_at,
        )
        for r, n in rows
    ]


@app.delete("/repos/{repo_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(no_demo_changes)])
def delete_repo(repo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    repo = db.scalar(select(Repo).where(Repo.id == repo_id, Repo.user_id == user.id))
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    busy = db.scalar(
        select(IndexJob).where(IndexJob.repo_id == repo.id, IndexJob.status.in_(["queued", "running"]))
    )
    if busy:
        # A running worker would otherwise write chunks for a repo that no longer exists.
        raise HTTPException(
            status_code=409, detail="This repo is being updated. Try again when the job finishes."
        )
    # The database deletes its chunks and their pieces (ON DELETE CASCADE).
    # Its old jobs stay in the activity list, with repo_id set to NULL.
    db.execute(delete(Repo).where(Repo.id == repo.id))
    db.commit()


@app.post("/ask", response_model=AskResponse, dependencies=[Depends(limit_questions)])
def ask_question(
    body: AskRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # The repo must belong to the logged-in user. Same 404 whether it is missing or someone else's.
    repo = db.scalar(select(Repo).where(Repo.id == body.repo_id, Repo.user_id == user.id))
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")

    add_fields(repo_id=repo.id)
    cached = answer_cache.get_cached(repo.id, repo.commit_sha, body.question)
    add_fields(cache_hit=cached is not None)
    if cached is not None:
        add_fields(refused=cached["refused"])
        response.headers["X-Cache"] = "HIT"
        return AskResponse(
            answer=cached["answer"], refused=cached["refused"], sources=[Source(**s) for s in cached["sources"]]
        )

    require_budget(user)
    start = time.perf_counter()
    messages, sources = prepare_answer(db, repo.id, body.question)
    add_fields(retrieval_ms=ms_since(start))
    start = time.perf_counter()
    answer, usage = complete_answer(messages)
    add_fields(model_ms=ms_since(start))
    log_tokens("ask", repo.id, usage)
    budget.spend(user.id, usage)
    is_refused = refused(answer)
    add_fields(refused=is_refused)
    answer_cache.store(repo.id, repo.commit_sha, body.question, answer, sources, is_refused)
    response.headers["X-Cache"] = "MISS"
    return AskResponse(answer=answer, refused=is_refused, sources=[Source(**s) for s in sources])

@app.post("/ask/stream", dependencies=[Depends(limit_questions)])
def ask_stream(
    body: AskRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    repo = db.scalar(select(Repo).where(Repo.id == body.repo_id, Repo.user_id == user.id))
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    stream_headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

    add_fields(repo_id=repo.id)
    cached = answer_cache.get_cached(repo.id, repo.commit_sha, body.question)
    add_fields(cache_hit=cached is not None)
    if cached is not None:
        add_fields(refused=cached["refused"])

        def cached_events():
            # The same events as a live answer, with the whole text in one token event.
            yield sse({"type": "sources", "sources": cached["sources"]})
            yield sse({"type": "token", "text": cached["answer"]})
            yield sse({"type": "done", "refused": cached["refused"]})

        return StreamingResponse(
            cached_events(), media_type="text/event-stream", headers={**stream_headers, "X-Cache": "HIT"}
        )

    require_budget(user)
    # Every database call happens here, before the stream starts
    repo_id, commit_sha, user_id = repo.id, repo.commit_sha, user.id
    start = time.perf_counter()
    messages, sources = prepare_answer(db, repo_id, body.question)
    add_fields(retrieval_ms=ms_since(start))

    def events():
        yield sse({"type": "sources", "sources": sources})
        text = ""
        usage: dict = {}
        model_start = time.perf_counter()
        try:
            for piece in stream_answer(messages, usage):
                if not text:
                    add_fields(first_token_ms=ms_since(model_start))
                text += piece
                yield sse({"type": "token", "text": piece})
        except Exception:
            logger.exception("streaming the answer failed")
            add_fields(model_ms=ms_since(model_start), stream_error=True)
            yield sse({"type": "error", "message": "The model call failed. Try again."})
            return  # errors are never cached
        add_fields(model_ms=ms_since(model_start))
        log_tokens("ask/stream", repo_id, usage or None)
        budget.spend(user_id, usage or None)
        is_refused = refused(text)
        add_fields(refused=is_refused)
        answer_cache.store(repo_id, commit_sha, body.question, text, sources, is_refused)
        yield sse({"type": "done", "refused": is_refused})

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={**stream_headers, "X-Cache": "MISS"}
    )

class AddRepoRequest(BaseModel):
    url: str = Field(min_length=1, max_length=300)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    status: str
    error: str | None
    summary: str | None
    repo_id: int | None
    created_at: datetime
    finished_at: datetime | None


@app.post("/repos", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(no_demo_changes)])
def add_repo_by_url(
    body: AddRepoRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    parsed = parse_github_url(body.url)
    if parsed is None:
        raise HTTPException(status_code=422, detail="Only https://github.com/owner/name URLs are accepted")
    owner, name = parsed
    full_name = f"{owner}/{name}"
    url = f"https://github.com/{full_name}"

    repo_count = db.scalar(select(func.count()).select_from(Repo).where(Repo.user_id == user.id))
    in_flight = db.scalars(
        select(IndexJob).where(IndexJob.user_id == user.id, IndexJob.status.in_(["queued", "running"]))
    ).all()
    if repo_count + len(in_flight) >= MAX_REPOS_PER_USER:
        raise HTTPException(status_code=409, detail=f"You can have at most {MAX_REPOS_PER_USER} repos")
    if db.scalar(select(Repo).where(Repo.user_id == user.id, Repo.name == full_name)):
        raise HTTPException(status_code=409, detail="You already added this repo")
    if any(job.url == url for job in in_flight):
        raise HTTPException(status_code=409, detail="This repo is already being indexed")

    job = IndexJob(user_id=user.id, url=url)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job  # a separate worker process picks it up


RECENT_JOBS = 20


@app.get("/jobs", response_model=list[JobOut])
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The user's most recent index jobs, newest first, for the activity list."""
    return db.scalars(
        select(IndexJob)
        .where(IndexJob.user_id == user.id)
        .order_by(IndexJob.created_at.desc(), IndexJob.id.desc())
        .limit(RECENT_JOBS)
    ).all()


@app.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.scalar(select(IndexJob).where(IndexJob.id == job_id, IndexJob.user_id == user.id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@app.post("/repos/{repo_id}/refresh", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(no_demo_changes)])
def refresh_repo_endpoint(
    repo_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    repo = db.scalar(select(Repo).where(Repo.id == repo_id, Repo.user_id == user.id))
    if repo is None:
        raise HTTPException(status_code=404, detail="Repo not found")
    if not repo.url:
        raise HTTPException(status_code=409, detail="This repo has no URL to update from")
    busy = db.scalar(
        select(IndexJob).where(IndexJob.repo_id == repo.id, IndexJob.status.in_(["queued", "running"]))
    )
    if busy:
        raise HTTPException(status_code=409, detail="This repo is already being updated")
    job = IndexJob(user_id=user.id, repo_id=repo.id, url=repo.url)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job