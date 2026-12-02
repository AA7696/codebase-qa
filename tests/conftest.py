"""Test setup: every test run gets a fresh, migrated codebase_qa_test database.

DATABASE_URL is switched to the test database here, before any app module is imported.
load_dotenv() never overrides a variable that is already set, so app.db and Alembic's
env.py both pick up the test URL.
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

load_dotenv()

TEST_DB_NAME = "codebase_qa_test"

_real_url = make_url(os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1))
_test_url = _real_url.set(database=TEST_DB_NAME)
os.environ["DATABASE_URL"] = _test_url.render_as_string(hide_password=False)

# Tests use Redis database 15, so they never touch the app's cache and limits in database 0.
TEST_REDIS_URL = "redis://127.0.0.1:6379/15"
os.environ["REDIS_URL"] = TEST_REDIS_URL

# Sign-up needs a Resend key; tests use a fake one, and the outbox fixture below makes sure
# nothing is ever sent.
os.environ["RESEND_API_KEY"] = "test-resend-key"
os.environ.pop("INVITE_CODE", None)

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402


def _recreate_test_database() -> None:
    # Connect to the real database only to drop and create the test one.
    admin = create_engine(_real_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def test_database():
    assert _test_url.database.endswith("_test"), "refusing to run tests against a non-test database"
    _recreate_test_database()
    command.upgrade(Config("alembic.ini"), "head")
    yield


@pytest.fixture(autouse=True)
def clean_redis():
    """Empty the test Redis database after each test (if Redis is running)."""
    yield
    import redis

    try:
        redis.Redis.from_url(TEST_REDIS_URL, socket_connect_timeout=0.5).flushdb()
    except redis.RedisError:
        pass


@pytest.fixture
def redis_down(monkeypatch):
    """Point the app at a port where nothing listens, as if Redis had stopped."""
    import redis

    from app import cache

    dead = redis.Redis.from_url(
        "redis://127.0.0.1:1/0", socket_connect_timeout=0.2, socket_timeout=0.2, decode_responses=True
    )
    monkeypatch.setattr(cache, "_client", dead)


@pytest.fixture(autouse=True)
def clean_tables(test_database):
    """Empty every table after each test, so tests do not depend on each other."""
    yield
    from app.db import engine
    from app.models import Base

    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client(test_database):
    # Imported here so the app is loaded only after the test database exists.
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Every test: emails go into this list instead of to Resend."""
    from app import mailer

    sent: list[dict] = []
    monkeypatch.setattr(mailer, "_deliver", sent.append)
    return sent


@pytest.fixture
def signup_and_login(client):
    """Returns a function: create a user and log in through the API, returning the auth header.
    The user is created directly (the email-code sign-up has its own tests), so each call
    uses only one of the per-IP auth attempts."""
    from app.db import SessionLocal
    from app.models import User
    from app.security import hash_password

    def _signup_and_login(email: str, password: str = "password123") -> dict:
        with SessionLocal() as db:
            db.add(User(email=email, password_hash=hash_password(password)))
            db.commit()
        response = client.post("/login", data={"username": email, "password": password})
        assert response.status_code == 200
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _signup_and_login


# A fake model and a user with an indexed repo, shared by the cache and budget tests.

SOURCES = [{"file": "src/requests/sessions.py", "name": "Session.mount", "start": 1, "end": 2, "via": "search"}]
ANSWER = "It registers an adapter [1]."


@pytest.fixture
def fake_model(monkeypatch):
    """Fake retrieval and model. calls["model"] counts model calls (both endpoints); each
    call reports calls["usage"] tokens (2,500 by default, like a real answer)."""
    from app import main

    calls = {"model": 0, "answer": ANSWER, "usage": {"prompt": 2000, "completion": 500}}

    def complete_answer(messages):
        calls["model"] += 1
        return calls["answer"], dict(calls["usage"])

    def prepare_answer(db, repo_id, question):
        return [{"role": "user", "content": question}], SOURCES

    def stream_answer(messages, usage=None):
        calls["model"] += 1
        if usage is not None:
            usage.update(calls["usage"])
        yield from calls["answer"].split(" ")[:1]
        yield " " + " ".join(calls["answer"].split(" ")[1:])

    monkeypatch.setattr(main, "complete_answer", complete_answer)
    monkeypatch.setattr(main, "prepare_answer", prepare_answer)
    monkeypatch.setattr(main, "stream_answer", stream_answer)
    return calls


@pytest.fixture
def owner(signup_and_login):
    """A signed-up user (a@example.com) with one indexed repo at a known commit."""
    from app.db import SessionLocal
    from app.models import Repo, User

    headers = signup_and_login("a@example.com")
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="a@example.com").one()
        repo = Repo(user_id=user.id, name="psf/requests", url="https://github.com/psf/requests", commit_sha="a" * 40)
        db.add(repo)
        db.commit()
        return {"headers": headers, "repo_id": repo.id, "user_id": user.id}
