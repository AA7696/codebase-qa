import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.chunker import chunk_repo
from app.db import SessionLocal
from app.embedding import get_embedder
from app.indexing import add_repo, refresh_repo
from app.models import IndexJob, Repo
from app.repos import MAX_CHUNKS, IndexingError, cloned_repo, parse_github_url

logger = logging.getLogger("app")

MAX_ATTEMPTS = 3
STALE_MINUTES = int(os.environ.get("JOB_STALE_MINUTES", "15"))


def claim_next_job() -> int | None:
    """Take the oldest queued job and mark it running. Safe with several workers (SKIP LOCKED)."""
    with SessionLocal() as db:
        job = db.scalar(
            select(IndexJob)
            .where(IndexJob.status == "queued")
            .order_by(IndexJob.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return None
        job_id = job.id
        job.status = "running"
        job.attempts += 1
        job.started_at = datetime.now(timezone.utc)
        db.commit()
        return job_id


def recover_stale_jobs() -> int:
    """Jobs left 'running' by a worker that died: queue them again, or fail them after too many tries."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=STALE_MINUTES)
    with SessionLocal() as db:
        stale = db.scalars(
            select(IndexJob)
            .where(IndexJob.status == "running", IndexJob.started_at < cutoff)
            .with_for_update(skip_locked=True)
        ).all()
        for job in stale:
            if job.attempts >= MAX_ATTEMPTS:
                job.status = "failed"
                job.error = "Indexing was interrupted too many times."
                job.finished_at = datetime.now(timezone.utc)
            else:
                job.status = "queued"
        db.commit()
        return len(stale)


def run_index_job(job_id: int) -> str:
    """Clone, chunk, embed and store one repo, new or an update of an existing one. Never raises."""
    with SessionLocal() as db:
        job = db.get(IndexJob, job_id)
        if job is None or job.status != "running":
            return "missing"
        try:
            parsed = parse_github_url(job.url)
            if parsed is None:
                raise IndexingError("Not a valid GitHub URL.")
            owner, name = parsed
            with cloned_repo(owner, name) as (path, sha):
                chunks, _skipped = chunk_repo(path)
            if not chunks:
                raise IndexingError("No Python code found in the repository.")
            if len(chunks) > MAX_CHUNKS:
                raise IndexingError(f"Too many chunks ({len(chunks)}; the limit is {MAX_CHUNKS}).")

            if job.repo_id is not None:  # an update of a repo that already exists
                repo = db.scalar(select(Repo).where(Repo.id == job.repo_id, Repo.user_id == job.user_id))
                if repo is None:
                    raise IndexingError("The repository no longer exists.")
                stats = refresh_repo(db, repo, chunks, get_embedder(), sha)
                job.summary = "unchanged {unchanged}, moved {moved}, added {added}, removed {removed}".format(**stats)
            else:
                repo = add_repo(
                    db, job.user_id, f"{owner}/{name}", chunks, get_embedder(), url=job.url, commit_sha=sha
                )
                job.repo_id = repo.id
                job.summary = f"indexed {len(chunks)} chunks"
            job.status = "done"
        except IndexingError as exc:
            db.rollback()
            job.status = "failed"
            job.error = str(exc)
        except Exception:
            logger.exception("indexing job %s failed", job_id)
            db.rollback()
            job.status = "failed"
            job.error = "Indexing failed unexpectedly."
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return job.status