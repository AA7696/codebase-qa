"""Login sessions (docs/limits_plan.md, part A): 15-minute access tokens, 7-day refresh tokens
that rotate on use, reuse detection, logout, and a password reset ending other sessions."""

import re
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app import sessions
from app.db import SessionLocal
from app.models import LoginSession
from app.security import JWT_SECRET


@pytest.fixture
def clock(monkeypatch):
    state = {"now": datetime.now(timezone.utc)}
    monkeypatch.setattr(sessions, "_now", lambda: state["now"])
    return state


def later(clock, **delta):
    clock["now"] = clock["now"] + timedelta(**delta)


def login(client, email="a@example.com", password="password123"):
    response = client.post("/login", data={"username": email, "password": password})
    assert response.status_code == 200
    return response.json()


def bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def refresh(client, token):
    return client.post("/token/refresh", json={"refresh_token": token})


@pytest.fixture
def user(signup_and_login):
    signup_and_login("a@example.com")  # creates the user (and one session)


def test_login_returns_a_refresh_token_and_a_15_minute_access_token(client, user):
    tokens = login(client)
    assert tokens["refresh_token"] and tokens["token_type"] == "bearer"
    payload = jwt.decode(tokens["access_token"], JWT_SECRET, algorithms=["HS256"])
    assert payload["exp"] - datetime.now(timezone.utc).timestamp() <= 15 * 60 + 5
    assert client.get("/me", headers=bearer(tokens)).status_code == 200
    with SessionLocal() as db:
        row = db.query(LoginSession).filter_by(id=payload["sid"]).one()
        assert row.token_hash != tokens["refresh_token"] and len(row.token_hash) == 64  # only a hash


def test_refresh_rotates_and_keeps_the_session(client, user, clock):
    first = login(client)
    second = refresh(client, first["refresh_token"]).json()
    assert second["refresh_token"] != first["refresh_token"]
    assert client.get("/me", headers=bearer(second)).status_code == 200
    assert client.get("/me", headers=bearer(first)).status_code == 200  # same session, still valid
    third = refresh(client, second["refresh_token"])
    assert third.status_code == 200


def test_two_tabs_refreshing_at_once_both_work(client, user, clock):
    tokens = login(client)
    a = refresh(client, tokens["refresh_token"])
    later(clock, seconds=5)
    b = refresh(client, tokens["refresh_token"])  # the same old token, within the grace period
    assert a.status_code == 200 and b.status_code == 200
    assert client.get("/me", headers=bearer(b.json())).status_code == 200


def test_an_old_refresh_token_used_later_ends_every_session(client, user, clock):
    stolen = login(client)
    other_device = login(client)
    fresh = refresh(client, stolen["refresh_token"]).json()
    later(clock, seconds=sessions.GRACE_SECONDS + 1)
    response = refresh(client, stolen["refresh_token"])
    assert response.status_code == 401
    # Every session of the user ended, including the rightful one and other devices.
    assert client.get("/me", headers=bearer(fresh)).status_code == 401
    assert client.get("/me", headers=bearer(other_device)).status_code == 401
    assert refresh(client, fresh["refresh_token"]).status_code == 401


def test_a_session_lasts_7_days_and_each_use_extends_it(client, user, clock):
    tokens = login(client)
    later(clock, days=6)
    tokens = refresh(client, tokens["refresh_token"]).json()
    later(clock, days=6)  # 12 days after login, but only 6 after the last use
    tokens = refresh(client, tokens["refresh_token"]).json()
    later(clock, days=7, seconds=1)  # unused for more than 7 days
    assert refresh(client, tokens["refresh_token"]).status_code == 401
    assert client.get("/me", headers=bearer(tokens)).status_code == 401


def test_logout_ends_the_session_at_once(client, user):
    tokens = login(client)
    other = login(client)
    assert client.post("/logout", json={"refresh_token": tokens["refresh_token"]}).status_code == 204
    assert client.get("/me", headers=bearer(tokens)).status_code == 401  # no 15-minute wait
    assert refresh(client, tokens["refresh_token"]).status_code == 401
    assert client.get("/me", headers=bearer(other)).status_code == 200  # other devices stay logged in
    # Logging out with an unknown token is harmless.
    assert client.post("/logout", json={"refresh_token": "nothing"}).status_code == 204


def test_an_unknown_refresh_token_is_refused(client, user):
    response = refresh(client, "not-a-real-token")
    assert response.status_code == 401
    assert response.json()["detail"] == "Your session has ended. Log in again."


def test_old_access_tokens_without_a_session_are_refused(client, user):
    with SessionLocal() as db:
        from app.models import User

        user_id = db.query(User).filter_by(email="a@example.com").one().id
    old = jwt.encode(
        {"sub": str(user_id), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, JWT_SECRET, algorithm="HS256"
    )
    assert client.get("/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401


def test_a_password_reset_logs_out_every_other_session(client, user, outbox, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "CODE_ATTEMPTS_PER_MINUTE", 1000)
    phone = login(client)
    assert client.post("/password/start", json={"email": "a@example.com"}).status_code == 200
    code = re.search(r"\b(\d{6})\b", outbox[-1]["text"]).group(1)
    token = client.post("/password/verify", json={"email": "a@example.com", "code": code}).json()["token"]
    response = client.post("/password/complete", json={"token": token, "password": "new-password"})
    assert response.status_code == 200
    new = response.json()
    assert new["refresh_token"]
    assert client.get("/me", headers=bearer(phone)).status_code == 401
    assert refresh(client, phone["refresh_token"]).status_code == 401
    assert client.get("/me", headers=bearer(new)).status_code == 200


def test_signup_returns_a_refresh_token(client, outbox, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "CODE_ATTEMPTS_PER_MINUTE", 1000)
    client.post("/signup/start", json={"email": "new@example.com"})
    code = re.search(r"\b(\d{6})\b", outbox[-1]["text"]).group(1)
    token = client.post("/signup/verify", json={"email": "new@example.com", "code": code}).json()["token"]
    tokens = client.post("/signup/complete", json={"token": token, "password": "password123"}).json()
    assert tokens["refresh_token"]
    assert refresh(client, tokens["refresh_token"]).status_code == 200


def test_refreshes_are_rate_limited_per_ip(client, user, monkeypatch):
    from app import ratelimit

    monkeypatch.setattr(ratelimit, "_now", lambda: 60 * 29_000_000 + 20.0)
    for _ in range(ratelimit.REFRESHES_PER_MINUTE):
        refresh(client, "x")
    response = refresh(client, "x")
    assert response.status_code == 429
