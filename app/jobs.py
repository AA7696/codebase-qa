import logging
from datetime import datetime, timezone

from app.chunker import chunk_repo
from app.db import SessionLocal
from app.embedding import get_embedder
from app.indexing import add_repo
from app.models import IndexJob
from app.repos import MAX_CHUNKS, IndexingError, cloned_repo, parse_github_url

logger = logging.getLogger("app")


def run_index_job(job_id: int) -> None:
    """Clone, chunk, embed and store one repo. Never raises: problems end up on the job row."""
    with SessionLocal() as db:
        job = db.get(IndexJob, job_id)
        if job is None or job.status != "queued":
            return
        job.status = "running"
        db.commit()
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
            repo = add_repo(
                db, job.user_id, f"{owner}/{name}", chunks, get_embedder(), url=job.url, commit_sha=sha
            )
            job.repo_id = repo.id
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