"""Step 8.3c: sign-up by invite code, and the shared demo account that can only ask."""

import pytest

from app.db import SessionLocal
from app.models import IndexJob, Repo, User
from tests.conftest import TEST_INVITE_CODE


def signup(client, code):
    return client.post("/signup", json={"email": "new@example.com", "password": "password123", "invite_code": code})


def test_signup_with_the_invite_code_works(client):
    assert signup(client, TEST_INVITE_CODE).status_code == 201


def test_signup_with_a_wrong_code_is_refused(client):
    response = signup(client, "guess")
    assert response.status_code == 403
    assert response.json()["detail"] == "That invite code is not valid."


def test_signup_without_a_code_is_refused(client):
    response = client.post("/signup", json={"email": "new@example.com", "password": "password123"})
    assert response.status_code == 403


def test_signup_is_closed_when_no_invite_code_is_configured(client, monkeypatch):
    monkeypatch.delenv("INVITE_CODE")
    response = signup(client, TEST_INVITE_CODE)
    assert response.status_code == 403
    assert response.json()["detail"] == "Sign-up is closed."
    with SessionLocal() as db:
        assert db.query(User).count() == 0


def test_me_reports_whether_the_account_is_the_demo(client, signup_and_login):
    headers = signup_and_login("a@example.com")
    assert client.get("/me", headers=headers).json()["is_demo"] is False


@pytest.fixture
def demo(client, signup_and_login):
    """A demo account with one repo, like scripts/create_demo_account.py makes."""
    headers = signup_and_login("demo@example.com")
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="demo@example.com").one()
        user.is_demo = True
        repo = Repo(user_id=user.id, name="psf/requests", url="https://github.com/psf/requests", commit_sha="a" * 40)
        db.add(repo)
        db.commit()
        return {"headers": headers, "repo_id": repo.id}


def test_demo_account_cannot_change_repositories(client, demo):
    message = {"detail": "The demo account cannot change repositories."}
    add = client.post("/repos", json={"url": "https://github.com/pallets/flask"}, headers=demo["headers"])
    refresh = client.post(f"/repos/{demo['repo_id']}/refresh", headers=demo["headers"])
    delete = client.delete(f"/repos/{demo['repo_id']}", headers=demo["headers"])
    for response in (add, refresh, delete):
        assert response.status_code == 403
        assert response.json() == message
    with SessionLocal() as db:
        assert db.query(Repo).count() == 1
        assert db.query(IndexJob).count() == 0


def test_demo_account_can_read_and_ask(client, demo, fake_model):
    assert client.get("/me", headers=demo["headers"]).json()["is_demo"] is True
    assert [r["id"] for r in client.get("/repos", headers=demo["headers"]).json()] == [demo["repo_id"]]
    assert client.get("/jobs", headers=demo["headers"]).status_code == 200
    response = client.post("/ask", json={"repo_id": demo["repo_id"], "question": "What does Session.mount do?"}, headers=demo["headers"])
    assert response.status_code == 200


def test_demo_script_creates_the_account_and_queues_requests(client):
    from scripts.create_demo_account import create_demo

    with SessionLocal() as db:
        assert create_demo(db, "Demo@Example.com", "demo-password") == (
            "Created demo account demo@example.com; psf/requests queued for indexing."
        )
        # Running it again resets the password and does not queue a second job.
        assert "Updated demo account" in create_demo(db, "demo@example.com", "new-password")
        user = db.query(User).filter_by(email="demo@example.com").one()
        assert user.is_demo is True
        assert db.query(IndexJob).filter_by(user_id=user.id).count() == 1
    response = client.post("/login", data={"username": "demo@example.com", "password": "new-password"})
    assert response.status_code == 200
