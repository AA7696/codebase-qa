"""A second user must not see or touch the first user's repos and jobs.

User A owns a repo and a job. User B owns nothing. For B, A's repo and job must look
exactly like ids that do not exist (404), never like "forbidden" (403), which would
reveal that they exist. User A asking for the same things is the control: it shows the
404s come from the ownership check, not from missing data.
"""

import pytest

from app.db import SessionLocal
from app.models import IndexJob, Repo, User


@pytest.fixture
def two_users(client, signup_and_login):
    a = signup_and_login("a@example.com")
    b = signup_and_login("b@example.com")
    with SessionLocal() as db:
        user_a = db.query(User).filter_by(email="a@example.com").one()
        repo = Repo(user_id=user_a.id, name="psf/requests", url="https://github.com/psf/requests")
        db.add(repo)
        db.flush()
        job = IndexJob(user_id=user_a.id, repo_id=repo.id, url=repo.url, status="done")
        db.add(job)
        db.commit()
        return {"a": a, "b": b, "repo_id": repo.id, "job_id": job.id}


def test_second_user_sees_an_empty_repo_list(client, two_users):
    assert [r["id"] for r in client.get("/repos", headers=two_users["a"]).json()] == [two_users["repo_id"]]
    response = client.get("/repos", headers=two_users["b"])
    assert response.status_code == 200
    assert response.json() == []


def test_second_user_cannot_read_the_first_users_job(client, two_users):
    path = f"/jobs/{two_users['job_id']}"
    assert client.get(path, headers=two_users["a"]).status_code == 200
    response = client.get(path, headers=two_users["b"])
    assert response.status_code == 404
    assert response.json() == client.get("/jobs/999999", headers=two_users["b"]).json()


def test_second_user_cannot_refresh_the_first_users_repo(client, two_users):
    path = f"/repos/{two_users['repo_id']}/refresh"
    response = client.post(path, headers=two_users["b"])
    assert response.status_code == 404
    assert response.json() == client.post("/repos/999999/refresh", headers=two_users["b"]).json()
    # Control, done last because it queues a job: the owner may refresh.
    assert client.post(path, headers=two_users["a"]).status_code == 202


@pytest.mark.parametrize("path", ["/ask", "/ask/stream"])
def test_second_user_cannot_ask_about_the_first_users_repo(client, two_users, path):
    # No control for the owner here: it would call the model. The 404 happens before
    # any retrieval or model call, so these tests cost nothing.
    body = {"repo_id": two_users["repo_id"], "question": "What does Session.mount do?"}
    response = client.post(path, json=body, headers=two_users["b"])
    assert response.status_code == 404
    missing = client.post(path, json={**body, "repo_id": 999999}, headers=two_users["b"])
    assert response.json() == missing.json()
