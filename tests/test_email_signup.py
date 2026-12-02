"""Open sign-up and password reset by a code sent to the email.

Emails go to the outbox fixture (conftest.py), never to Resend. The per-IP limit for these steps is
raised here so the multi-step flows are not cut off; test_ratelimit.py covers that limit.
"""

import re
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest

from app import email_codes, mailer
from app.db import SessionLocal
from app.mailer import _deliver as real_deliver  # imported before the outbox fixture replaces it
from app.models import EmailCode, User
from app.security import JWT_SECRET



@pytest.fixture(autouse=True)
def no_ip_limit(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "CODE_ATTEMPTS_PER_MINUTE", 1000)


@pytest.fixture
def clock(monkeypatch):
    """The codes' clock, starting at the real time (sign-up tokens are JWTs, whose expiry the
    JWT library checks against the real clock); clock["now"] can be moved forward."""
    state = {"now": datetime.now(timezone.utc).replace(microsecond=0)}
    monkeypatch.setattr(email_codes, "_now", lambda: state["now"])
    return state


def later(clock, **delta):
    clock["now"] = clock["now"] + timedelta(**delta)


def code_in(email: dict) -> str:
    return re.search(r"\b(\d{6})\b", email["text"]).group(1)


def start(client, email="new@example.com", kind="signup"):
    path = "/signup/start" if kind == "signup" else "/password/start"
    return client.post(path, json={"email": email})


def verify(client, code, email="new@example.com", kind="signup"):
    path = "/signup/verify" if kind == "signup" else "/password/verify"
    return client.post(path, json={"email": email, "code": code})


def complete(client, token, password="password123", kind="signup"):
    path = "/signup/complete" if kind == "signup" else "/password/complete"
    return client.post(path, json={"token": token, "password": password})


def existing_user(email="old@example.com", password="old-password", is_demo=False):
    from app.security import hash_password

    with SessionLocal() as db:
        db.add(User(email=email, password_hash=hash_password(password), is_demo=is_demo))
        db.commit()


# Sign-up


def test_signup_happy_path_logs_the_new_user_in(client, outbox, clock):
    response = start(client, "New@Example.com")
    assert response.status_code == 200
    assert "new@example.com" in response.json()["message"]
    assert len(outbox) == 1
    email = outbox[0]
    assert email["to"] == ["new@example.com"]
    assert email["from"] == mailer.DEFAULT_FROM
    assert not re.search(r"\d", email["subject"])  # the code is only in the body
    assert "10 minutes" in email["text"]

    token = verify(client, code_in(email)).json()["token"]
    response = complete(client, token)
    assert response.status_code == 201
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    me = client.get("/me", headers=headers).json()
    assert me["email"] == "new@example.com" and me["is_demo"] is False
    # The chosen password works for logging in later.
    assert client.post("/login", data={"username": "new@example.com", "password": "password123"}).status_code == 200


def test_the_code_is_stored_only_as_a_hash(client, outbox, clock):
    start(client)
    with SessionLocal() as db:
        row = db.query(EmailCode).one()
    assert len(row.code_hash) == 64 and code_in(outbox[0]) not in row.code_hash


def test_an_existing_email_is_told_to_log_in(client, outbox):
    existing_user("old@example.com")
    response = start(client, "old@example.com")
    assert response.status_code == 409
    assert response.json()["detail"] == "An account with this email already exists. Log in instead."
    assert outbox == []


def test_a_wrong_code_counts_down_and_the_right_one_still_works(client, outbox, clock):
    start(client)
    wrong = "000000" if code_in(outbox[0]) != "000000" else "111111"
    response = verify(client, wrong)
    assert response.status_code == 400
    assert response.json()["detail"] == "That code is not right. 4 tries left."
    assert verify(client, code_in(outbox[0])).status_code == 200


def test_five_wrong_tries_use_the_code_up(client, outbox, clock):
    start(client)
    code = code_in(outbox[0])
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(email_codes.MAX_TRIES - 1):
        verify(client, wrong)
    assert "now used up" in verify(client, wrong).json()["detail"]
    response = verify(client, code)
    assert response.status_code == 400
    assert response.json()["detail"].startswith("This code has expired or is no longer valid")


def test_a_code_expires_after_ten_minutes(client, outbox, clock):
    start(client)
    later(clock, minutes=10, seconds=1)
    assert verify(client, code_in(outbox[0])).json()["detail"].startswith("This code has expired")


def test_verifying_without_asking_for_a_code_fails(client):
    assert verify(client, "123456").status_code == 400


def test_a_new_code_needs_a_minute_and_replaces_the_old_one(client, outbox, clock):
    start(client)
    response = start(client)
    assert response.status_code == 429
    assert response.json()["detail"] == "Wait 60 seconds before asking for a new code."
    assert response.headers["retry-after"] == "60"
    later(clock, seconds=61)
    assert start(client).status_code == 200
    old, new = code_in(outbox[0]), code_in(outbox[1])
    if old != new:
        assert verify(client, old).status_code == 400
    assert verify(client, new).status_code == 200


def test_at_most_five_codes_per_email_per_day(client, outbox, clock):
    # Mid-morning UTC, so the five sends never cross midnight. No tokens are made here.
    today = clock["now"].replace(hour=10, minute=0, second=0)
    clock["now"] = today
    for _ in range(email_codes.CODES_PER_DAY):
        assert start(client).status_code == 200
        later(clock, seconds=61)
    response = start(client)
    assert response.status_code == 429
    assert response.json()["detail"] == "Too many codes for this email today. Try again tomorrow."
    assert start(client, "other@example.com").status_code == 200  # the cap is per email
    clock["now"] = today.replace(hour=0, minute=1) + timedelta(days=1)
    assert start(client).status_code == 200


def test_the_signup_token_works_only_once(client, outbox, clock):
    start(client)
    token = verify(client, code_in(outbox[0])).json()["token"]
    assert complete(client, token).status_code == 201
    response = complete(client, token, password="another-password")
    assert response.status_code == 400
    assert response.json()["detail"] == "Your email check has expired. Start again."


def test_the_signup_token_expires_after_fifteen_minutes(client, outbox, clock):
    start(client)
    issued = clock["now"]
    token = verify(client, code_in(outbox[0])).json()["token"]
    payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    assert payload["exp"] - issued.timestamp() == email_codes.TOKEN_MINUTES * 60
    # The same token, but already past its expiry (the JWT library checks it with the real clock).
    payload["exp"] = int(datetime.now(timezone.utc).timestamp()) - 1
    expired = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    assert complete(client, expired).status_code == 400
    assert complete(client, token).status_code == 201


def test_asking_for_a_new_code_cancels_an_unused_token(client, outbox, clock):
    start(client)
    token = verify(client, code_in(outbox[0])).json()["token"]
    later(clock, seconds=61)
    start(client)
    assert complete(client, token).status_code == 400


def test_a_signup_token_is_not_a_login_token(client, outbox, clock):
    start(client)
    token = verify(client, code_in(outbox[0])).json()["token"]
    assert client.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_a_short_password_is_refused(client, outbox, clock):
    start(client)
    token = verify(client, code_in(outbox[0])).json()["token"]
    assert complete(client, token, password="short").status_code == 422
    assert complete(client, token).status_code == 201  # the token was not used up


def test_signup_is_closed_without_a_resend_key(client, outbox, monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY")
    response = start(client)
    assert response.status_code == 503
    assert response.json()["detail"] == "Sign-up is not available right now. Try again later."
    assert outbox == []


def test_when_resend_is_down_nothing_is_counted(client, outbox, clock, monkeypatch):
    def broken(payload):
        raise mailer.EmailError("down")

    monkeypatch.setattr(mailer, "_deliver", broken)
    response = start(client)
    assert response.status_code == 503
    assert response.json()["detail"] == "We could not send the email. Try again in a few minutes."
    monkeypatch.setattr(mailer, "_deliver", outbox.append)
    assert start(client).status_code == 200  # no cooldown from the failed attempt


# Password reset


def test_password_reset_happy_path(client, outbox, clock):
    existing_user("old@example.com", "old-password")
    assert start(client, "old@example.com", kind="reset").status_code == 200
    email = outbox[0]
    assert email["subject"] == "Reset your Codebase Q&A password"
    token = verify(client, code_in(email), "old@example.com", kind="reset").json()["token"]
    response = complete(client, token, password="new-password", kind="reset")
    assert response.status_code == 200
    assert client.get("/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"}).status_code == 200
    login = lambda pw: client.post("/login", data={"username": "old@example.com", "password": pw}).status_code
    assert login("new-password") == 200
    assert login("old-password") == 401
    assert complete(client, token, password="third-password", kind="reset").status_code == 400  # once only


def test_reset_for_an_unknown_email_says_so(client, outbox):
    response = start(client, "nobody@example.com", kind="reset")
    assert response.status_code == 404
    assert response.json()["detail"] == "No account with this email."
    assert outbox == []


def test_the_demo_accounts_password_cannot_be_reset(client, outbox):
    existing_user("demo@example.com", is_demo=True)
    assert start(client, "demo@example.com", kind="reset").status_code == 403
    assert outbox == []


def test_reset_and_signup_tokens_and_codes_do_not_mix(client, outbox, clock):
    existing_user("old@example.com", "old-password")
    start(client, "old@example.com", kind="reset")
    reset_code = code_in(outbox[0])
    # A reset code does not verify a sign-up.
    assert verify(client, reset_code, "old@example.com", kind="signup").status_code == 400
    reset_token = verify(client, reset_code, "old@example.com", kind="reset").json()["token"]
    assert complete(client, reset_token, kind="signup").status_code == 400

    start(client, "new@example.com")
    signup_token = verify(client, code_in(outbox[1])).json()["token"]
    assert complete(client, signup_token, kind="reset").status_code == 400
    # Both still work for their own purpose.
    assert complete(client, signup_token).status_code == 201
    assert complete(client, reset_token, kind="reset").status_code == 200


# The Resend client itself (no network: httpx.post is replaced)


def test_deliver_sends_the_key_and_reports_failures(monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append((url, headers))
        return httpx.Response(fake_post.status, text='{"message":"domain not verified"}')

    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    payload = mailer.build_code_email("a@example.com", "signup", "123456", 10)

    fake_post.status = 200
    real_deliver(payload)
    assert calls[0] == (mailer.RESEND_URL, {"Authorization": "Bearer test-resend-key"})

    fake_post.status = 403
    with pytest.raises(mailer.EmailError):
        real_deliver(payload)

    def unreachable(*args, **kwargs):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(mailer.httpx, "post", unreachable)
    with pytest.raises(mailer.EmailError):
        real_deliver(payload)

    monkeypatch.delenv("RESEND_API_KEY")
    with pytest.raises(mailer.EmailError):
        real_deliver(payload)


def test_email_from_can_be_set(monkeypatch):
    monkeypatch.setenv("EMAIL_FROM", "Someone <hi@example.com>")
    assert mailer.build_code_email("a@example.com", "reset", "123456", 10)["from"] == "Someone <hi@example.com>"
