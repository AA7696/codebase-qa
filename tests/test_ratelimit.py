"""Step 8.2b: rate limits.

Questions go to a repo id that does not exist, so each request is counted by the limiter
and then answered with a cheap 404: no model calls, no tokens spent.
"""

import pytest
from fastapi.testclient import TestClient

from app.ratelimit import AUTH_ATTEMPTS_PER_MINUTE, CODE_ATTEMPTS_PER_MINUTE, QUESTIONS_PER_MINUTE

MISSING_REPO = {"repo_id": 999999, "question": "What does Session.mount do?"}


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    """Freeze the limiter's clock 20 s into a minute, so no burst crosses a window boundary."""
    from app import ratelimit

    monkeypatch.setattr(ratelimit, "_now", lambda: 60 * 29_000_000 + 20.0)


def test_retry_after_counts_down_to_the_next_minute(client, signup_and_login, monkeypatch):
    from app import ratelimit

    user = signup_and_login("a@example.com")
    for _ in range(QUESTIONS_PER_MINUTE):
        client.post("/ask", json=MISSING_REPO, headers=user)
    response = client.post("/ask", json=MISSING_REPO, headers=user)
    assert response.headers["retry-after"] == "40"  # frozen 20 s into the minute
    # A minute later the window has moved on and questions are allowed again.
    monkeypatch.setattr(ratelimit, "_now", lambda: 60 * 29_000_001 + 20.0)
    assert client.post("/ask", json=MISSING_REPO, headers=user).status_code == 404


def assert_limited(response, message_start: str):
    assert response.status_code == 429
    assert response.json()["detail"].startswith(message_start)
    assert 1 <= int(response.headers["retry-after"]) <= 60


def test_eleventh_question_in_a_minute_is_refused(client, signup_and_login):
    user = signup_and_login("a@example.com")
    for _ in range(QUESTIONS_PER_MINUTE):
        assert client.post("/ask", json=MISSING_REPO, headers=user).status_code == 404
    assert_limited(client.post("/ask", json=MISSING_REPO, headers=user), "Too many questions")


def test_ask_and_ask_stream_share_one_limit(client, signup_and_login):
    user = signup_and_login("a@example.com")
    for i in range(QUESTIONS_PER_MINUTE):
        path = "/ask" if i % 2 else "/ask/stream"
        assert client.post(path, json=MISSING_REPO, headers=user).status_code == 404
    assert_limited(client.post("/ask/stream", json=MISSING_REPO, headers=user), "Too many questions")


def test_one_users_limit_does_not_affect_another(client, signup_and_login):
    a = signup_and_login("a@example.com")
    b = signup_and_login("b@example.com")
    for _ in range(QUESTIONS_PER_MINUTE + 1):
        client.post("/ask", json=MISSING_REPO, headers=a)
    assert client.post("/ask", json=MISSING_REPO, headers=b).status_code == 404


def test_sixth_login_attempt_in_a_minute_is_refused(client, signup_and_login):
    signup_and_login("a@example.com")  # one login: 1 attempt used
    wrong = {"username": "a@example.com", "password": "wrong-password"}
    for _ in range(AUTH_ATTEMPTS_PER_MINUTE - 1):
        assert client.post("/login", data=wrong).status_code == 401
    assert_limited(client.post("/login", data=wrong), "Too many attempts")


def test_signup_and_reset_steps_share_their_own_limit(client):
    for i in range(CODE_ATTEMPTS_PER_MINUTE - 1):
        assert client.post("/signup/start", json={"email": f"user{i}@example.com"}).status_code == 200
    assert client.post("/password/start", json={"email": "nobody@example.com"}).status_code == 404
    assert_limited(client.post("/signup/start", json={"email": "late@example.com"}), "Too many attempts")
    assert_limited(client.post("/password/verify", json={"email": "a@example.com", "code": "123456"}), "Too many attempts")
    # Login has its own, separate limit, so it still works.
    assert client.post("/login", data={"username": "nobody@example.com", "password": "x"}).status_code == 401


def test_login_attempts_do_not_use_up_the_signup_limit(client):
    wrong = {"username": "nobody@example.com", "password": "wrong-password"}
    for _ in range(AUTH_ATTEMPTS_PER_MINUTE + 1):
        client.post("/login", data=wrong)
    assert client.post("/signup/start", json={"email": "new@example.com"}).status_code == 200


@pytest.fixture
def from_next_server():
    """A client connecting from 127.0.0.1, like the Next.js server (a trusted proxy)."""
    from app.main import app

    with TestClient(app, client=("127.0.0.1", 50000)) as c:
        yield c


@pytest.fixture
def from_stranger():
    """A client connecting from an address that is not a trusted proxy."""
    from app.main import app

    with TestClient(app, client=("203.0.113.9", 50000)) as c:
        yield c


def burn_auth_limit(client, headers: dict):
    wrong = {"username": "nobody@example.com", "password": "wrong-password"}
    for _ in range(AUTH_ATTEMPTS_PER_MINUTE):
        assert client.post("/login", data=wrong, headers=headers).status_code == 401
    return client.post("/login", data=wrong, headers=headers)


def test_trusted_proxy_forwarded_ips_are_counted_separately(from_next_server):
    visitor_1 = {"X-Forwarded-For": "198.51.100.1"}
    visitor_2 = {"X-Forwarded-For": "198.51.100.2"}
    assert burn_auth_limit(from_next_server, visitor_1).status_code == 429
    # Another visitor behind the same Next.js server is not locked out.
    wrong = {"username": "nobody@example.com", "password": "wrong-password"}
    assert from_next_server.post("/login", data=wrong, headers=visitor_2).status_code == 401


def test_forwarded_ip_from_an_untrusted_address_is_ignored(from_stranger):
    # A stranger rotating fake X-Forwarded-For values is still counted by its real address.
    wrong = {"username": "nobody@example.com", "password": "wrong-password"}
    for i in range(AUTH_ATTEMPTS_PER_MINUTE):
        fake = {"X-Forwarded-For": f"198.51.100.{i}"}
        assert from_stranger.post("/login", data=wrong, headers=fake).status_code == 401
    response = from_stranger.post("/login", data=wrong, headers={"X-Forwarded-For": "198.51.100.99"})
    assert_limited(response, "Too many attempts")


def test_nothing_is_limited_when_redis_is_down(client, signup_and_login, redis_down):
    user = signup_and_login("a@example.com")
    for _ in range(QUESTIONS_PER_MINUTE + 3):
        assert client.post("/ask", json=MISSING_REPO, headers=user).status_code == 404
