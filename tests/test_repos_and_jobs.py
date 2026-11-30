"""Step 8.1a: the backend changes the frontend needs.

GET /repos gains url, commit_sha, chunk_count and created_at. GET /jobs lists recent jobs.
Jobs gain created_at and finished_at. DELETE /repos/{id} removes a repo, but not while
it is being indexed. Every endpoint is also checked against a second user.
"""

from datetime import datetime, timezone

import pytest

from app.db import SessionLocal
from app.models import EMBEDDING_DIM, Chunk, IndexJob, Piece, Repo, User

URL = "https://github.com/psf/requests"


def parse_time(value: str) -> datetime:
    """The API sends UTC times ending in Z; fromisoformat accepts Z only from Python 3.11."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def user_id(email: str) -> int:
    with SessionLocal() as db:
        return db.query(User).filter_by(email=email).one().id


def add_repo(owner_id: int, name: str = "psf/requests", chunks: int = 0) -> int:
    """A repo with some chunks, each with one piece (embedding)."""
    with SessionLocal() as db:
        repo = Repo(user_id=owner_id, name=name, url=URL, commit_sha="a" * 40)
        db.add(repo)
        db.flush()
        for i in range(chunks):
            chunk = Chunk(
                repo_id=repo.id, file="src/requests/x.py", name=f"f{i}", kind="code",
                start_line=i + 1, end_line=i + 1, code=f"def f{i}(): pass", search_text=f"f{i}",
            )
            db.add(chunk)
            db.flush()
            db.add(Piece(chunk_id=chunk.id, embedding=[0.0] * EMBEDDING_DIM))
        db.commit()
        return repo.id


def add_job(owner_id: int, repo_id: int | None = None, status: str = "done") -> int:
    with SessionLocal() as db:
        job = IndexJob(user_id=owner_id, repo_id=repo_id, url=URL, status=status)
        if status in ("done", "failed"):
            job.finished_at = datetime.now(timezone.utc)
        db.add(job)
        db.commit()
        return job.id


@pytest.fixture
def users(signup_and_login):
    a = signup_and_login("a@example.com")
    b = signup_and_login("b@example.com")
    return {"a": a, "b": b, "a_id": user_id("a@example.com")}


# GET /repos


def test_repo_list_has_the_new_fields_and_counts_chunks(client, users):
    with_chunks = add_repo(users["a_id"], "psf/requests", chunks=3)
    empty = add_repo(users["a_id"], "pallets/itsdangerous", chunks=0)
    repos = client.get("/repos", headers=users["a"]).json()
    assert [(r["id"], r["chunk_count"]) for r in repos] == [(with_chunks, 3), (empty, 0)]
    first = repos[0]
    assert first["url"] == URL
    assert first["commit_sha"] == "a" * 40
    parse_time(first["created_at"])  # a real timestamp


def test_repo_list_never_shows_another_users_repos(client, users):
    add_repo(users["a_id"], chunks=2)
    assert client.get("/repos", headers=users["b"]).json() == []


# GET /jobs and the job fields


def test_job_list_is_newest_first_with_timestamps(client, users):
    first = add_job(users["a_id"], status="done")
    second = add_job(users["a_id"], status="queued")
    jobs = client.get("/jobs", headers=users["a"]).json()
    assert [j["id"] for j in jobs] == [second, first]
    assert jobs[0]["finished_at"] is None  # still queued
    parse_time(jobs[1]["finished_at"])
    parse_time(jobs[1]["created_at"])


def test_job_list_shows_at_most_20(client, users):
    for _ in range(25):
        add_job(users["a_id"])
    assert len(client.get("/jobs", headers=users["a"]).json()) == 20


def test_job_list_never_shows_another_users_jobs(client, users):
    add_job(users["a_id"])
    assert client.get("/jobs", headers=users["b"]).json() == []


def test_single_job_has_the_new_fields(client, users):
    job_id = add_job(users["a_id"], status="done")
    job = client.get(f"/jobs/{job_id}", headers=users["a"]).json()
    parse_time(job["created_at"])
    parse_time(job["finished_at"])


# DELETE /repos/{id}


def counts(repo_id: int) -> tuple[int, int, int]:
    """(repos, chunks, pieces) left for this repo id."""
    with SessionLocal() as db:
        repos = db.query(Repo).filter_by(id=repo_id).count()
        chunks = db.query(Chunk).filter_by(repo_id=repo_id).count()
        pieces = db.query(Piece).join(Chunk, Piece.chunk_id == Chunk.id).filter(Chunk.repo_id == repo_id).count()
        orphans = db.query(Piece).outerjoin(Chunk, Piece.chunk_id == Chunk.id).filter(Chunk.id.is_(None)).count()
    assert orphans == 0
    return repos, chunks, pieces


def test_owner_deletes_a_repo_with_its_chunks_and_pieces(client, users):
    repo_id = add_repo(users["a_id"], chunks=3)
    old_job = add_job(users["a_id"], repo_id=repo_id, status="done")
    assert counts(repo_id) == (1, 3, 3)

    response = client.delete(f"/repos/{repo_id}", headers=users["a"])
    assert response.status_code == 204
    assert counts(repo_id) == (0, 0, 0)
    # The old job stays in the activity list, no longer linked to a repo.
    job = client.get(f"/jobs/{old_job}", headers=users["a"]).json()
    assert job["repo_id"] is None
    # Deleting again: it is gone.
    assert client.delete(f"/repos/{repo_id}", headers=users["a"]).status_code == 404


def test_second_user_cannot_delete_the_first_users_repo(client, users):
    repo_id = add_repo(users["a_id"], chunks=2)
    response = client.delete(f"/repos/{repo_id}", headers=users["b"])
    assert response.status_code == 404
    assert response.json() == client.delete("/repos/999999", headers=users["b"]).json()
    assert counts(repo_id) == (1, 2, 2)


@pytest.mark.parametrize("status", ["queued", "running"])
def test_repo_cannot_be_deleted_while_it_is_being_indexed(client, users, status):
    repo_id = add_repo(users["a_id"], chunks=2)
    add_job(users["a_id"], repo_id=repo_id, status=status)
    response = client.delete(f"/repos/{repo_id}", headers=users["a"])
    assert response.status_code == 409
    assert response.json() == {"detail": "This repo is being updated. Try again when the job finishes."}
    assert counts(repo_id) == (1, 2, 2)
