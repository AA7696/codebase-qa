"""The seven cases from scripts/step7_webhook_test.py, run without a server or network.

Each test checks the response and how many index jobs exist afterwards, because the
point of most cases is that NO job is queued.
"""

import hashlib
import hmac
import json

import pytest

from app.db import SessionLocal
from app.models import IndexJob, Repo, User

SECRET = "test-webhook-secret"
REPO = {"html_url": "https://github.com/psf/requests", "default_branch": "main"}
PUSH = {"ref": "refs/heads/main", "repository": REPO}


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def send(client, event: str, payload: dict, signature: str | None = "valid"):
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "X-GitHub-Event": event}
    if signature == "valid":
        headers["X-Hub-Signature-256"] = sign(body)
    elif signature == "wrong":
        headers["X-Hub-Signature-256"] = sign(body, "not-the-secret")
    return client.post("/webhooks/github", content=body, headers=headers)


def job_count() -> int:
    with SessionLocal() as db:
        return db.query(IndexJob).count()


@pytest.fixture(autouse=True)
def webhook_secret(monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", SECRET)


@pytest.fixture
def indexed_repo(client):
    """A user who has added psf/requests, so a push to it has a repo to refresh."""
    with SessionLocal() as db:
        user = User(email="owner@example.com", password_hash="not-used")
        db.add(user)
        db.flush()
        repo = Repo(user_id=user.id, name="psf/requests", url=REPO["html_url"])
        db.add(repo)
        db.commit()
        return repo.id


def test_1_no_signature_is_rejected(client, indexed_repo):
    response = send(client, "push", PUSH, signature=None)
    assert response.status_code == 401
    assert job_count() == 0


def test_2_wrong_signature_is_rejected(client, indexed_repo):
    response = send(client, "push", PUSH, signature="wrong")
    assert response.status_code == 401
    assert job_count() == 0


def test_3_ping_gets_pong(client, indexed_repo):
    response = send(client, "ping", {"zen": "hi"})
    assert response.status_code == 202
    assert response.json() == {"status": "pong"}
    assert job_count() == 0


def test_4_push_to_another_branch_is_ignored(client, indexed_repo):
    response = send(client, "push", {"ref": "refs/heads/dev", "repository": REPO})
    assert response.status_code == 202
    assert response.json() == {"status": "ignored", "reason": "not the default branch"}
    assert job_count() == 0


def test_5_push_to_an_unknown_repo_queues_nothing(client, indexed_repo):
    unknown = {**PUSH, "repository": {**REPO, "html_url": "https://github.com/nobody/nothing"}}
    response = send(client, "push", unknown)
    assert response.status_code == 202
    assert response.json() == {"status": "accepted", "jobs_queued": 0}
    assert job_count() == 0


def test_6_push_to_the_default_branch_queues_one_refresh(client, indexed_repo):
    response = send(client, "push", PUSH)
    assert response.status_code == 202
    assert response.json() == {"status": "accepted", "jobs_queued": 1}
    with SessionLocal() as db:
        jobs = db.query(IndexJob).all()
    assert [(j.repo_id, j.status) for j in jobs] == [(indexed_repo, "queued")]


def test_7_same_push_again_does_not_queue_a_second_job(client, indexed_repo):
    assert send(client, "push", PUSH).json()["jobs_queued"] == 1
    response = send(client, "push", PUSH)
    assert response.status_code == 202
    assert response.json() == {"status": "accepted", "jobs_queued": 0}
    assert job_count() == 1


# Behaviours beyond the seven script cases


def test_one_push_queues_a_refresh_for_every_user_with_that_repo(client, indexed_repo):
    with SessionLocal() as db:
        other = User(email="second@example.com", password_hash="not-used")
        db.add(other)
        db.flush()
        db.add(Repo(user_id=other.id, name="psf/requests", url=REPO["html_url"]))
        db.commit()
    response = send(client, "push", PUSH)
    assert response.json() == {"status": "accepted", "jobs_queued": 2}
    with SessionLocal() as db:
        owners = sorted(j.user_id for j in db.query(IndexJob).all())
    assert len(set(owners)) == 2


def test_repo_url_matches_regardless_of_case(client, indexed_repo):
    shouting = {**PUSH, "repository": {**REPO, "html_url": "https://github.com/PSF/Requests"}}
    response = send(client, "push", shouting)
    assert response.json() == {"status": "accepted", "jobs_queued": 1}


def test_missing_secret_gives_503(client, indexed_repo, monkeypatch):
    monkeypatch.delenv("GITHUB_WEBHOOK_SECRET")
    response = send(client, "push", PUSH)
    assert response.status_code == 503
    assert job_count() == 0


def test_body_over_1_mb_gives_413(client, indexed_repo):
    response = send(client, "push", {**PUSH, "padding": "x" * 1_000_001})
    assert response.status_code == 413
    assert job_count() == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"repository": REPO},  # no ref
        {"ref": "refs/heads/main"},  # no repository
        {"ref": "refs/heads/main", "repository": "psf/requests"},  # repository is not an object
    ],
)
def test_malformed_push_gives_400(client, indexed_repo, payload):
    response = send(client, "push", payload)
    assert response.status_code == 400
    assert job_count() == 0
