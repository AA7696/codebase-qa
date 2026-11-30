"""Step 8.2c: answer cache.

The model and retrieval are replaced by fakes that count calls, so no tokens are spent and
the tests can prove that a cache hit never reaches the model.
"""

import json

import pytest

from app.db import SessionLocal
from app.models import Repo
from tests.conftest import ANSWER, SOURCES


def ask(client, owner, question="What does Session.mount do?"):
    return client.post("/ask", json={"repo_id": owner["repo_id"], "question": question}, headers=owner["headers"])


def stream(client, owner, question="What does Session.mount do?"):
    response = client.post("/ask/stream", json={"repo_id": owner["repo_id"], "question": question}, headers=owner["headers"])
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    return response, events


def set_commit(repo_id: int, sha: str | None):
    with SessionLocal() as db:
        db.get(Repo, repo_id).commit_sha = sha
        db.commit()


def test_repeated_question_is_answered_from_the_cache(client, owner, fake_model):
    first = ask(client, owner)
    second = ask(client, owner)
    assert first.headers["x-cache"] == "MISS" and second.headers["x-cache"] == "HIT"
    assert second.json() == first.json()
    assert fake_model["model"] == 1


def test_spacing_and_case_do_not_matter(client, owner, fake_model):
    ask(client, owner, "What does Session.mount do?")
    assert ask(client, owner, "  what DOES   session.mount do?  ").headers["x-cache"] == "HIT"
    assert fake_model["model"] == 1


def test_a_new_commit_is_a_miss(client, owner, fake_model):
    ask(client, owner)
    set_commit(owner["repo_id"], "b" * 40)
    assert ask(client, owner).headers["x-cache"] == "MISS"
    assert fake_model["model"] == 2


def test_repo_without_a_commit_is_never_cached(client, owner, fake_model):
    set_commit(owner["repo_id"], None)
    ask(client, owner)
    assert ask(client, owner).headers["x-cache"] == "MISS"
    assert fake_model["model"] == 2


def test_refusals_are_cached(client, owner, fake_model):
    fake_model["answer"] = "I don't know based on the retrieved code."
    assert ask(client, owner).json()["refused"] is True
    second = ask(client, owner)
    assert second.headers["x-cache"] == "HIT" and second.json()["refused"] is True
    assert fake_model["model"] == 1


def test_stream_hit_sends_the_same_events_without_the_model(client, owner, fake_model):
    first, live = stream(client, owner)
    second, cached = stream(client, owner)
    assert first.headers["x-cache"] == "MISS" and second.headers["x-cache"] == "HIT"
    assert [e["type"] for e in cached] == ["sources", "token", "done"]
    assert cached[0]["sources"] == SOURCES
    assert "".join(e["text"] for e in live if e["type"] == "token") == cached[1]["text"] == ANSWER
    assert fake_model["model"] == 1


def test_ask_and_stream_share_the_cache(client, owner, fake_model):
    stream(client, owner)
    assert ask(client, owner).headers["x-cache"] == "HIT"
    assert fake_model["model"] == 1


def test_a_failed_stream_is_not_cached(client, owner, fake_model, monkeypatch):
    from app import main

    def broken(messages, usage=None):
        fake_model["model"] += 1
        yield "partial"
        raise RuntimeError("model down")

    monkeypatch.setattr(main, "stream_answer", broken)
    _, events = stream(client, owner)
    assert events[-1]["type"] == "error"
    assert ask(client, owner).headers["x-cache"] == "MISS"


def test_redis_down_means_no_cache_and_no_model_call(client, owner, fake_model, redis_down):
    # No cache to read, and the daily budget cannot be checked, so the model is not called (8.3b).
    assert ask(client, owner).status_code == 503
    assert fake_model["model"] == 0


def test_one_users_cache_never_answers_another_users_repo(client, owner, fake_model, signup_and_login):
    ask(client, owner)
    other = signup_and_login("b@example.com")
    response = client.post("/ask", json={"repo_id": owner["repo_id"], "question": "What does Session.mount do?"}, headers=other)
    assert response.status_code == 404
