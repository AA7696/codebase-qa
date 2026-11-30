"""Step 8.3b: daily token budget per user.

The fake model reports 2,500 tokens per answer. Each test asks different questions, so
nothing comes from the cache unless the test means it to.
"""

from datetime import datetime, timedelta, timezone

import pytest

from app import budget
from tests.test_answer_cache import ask, stream

BUDGET_MESSAGE = "You have used today's question budget. It resets at 00:00 UTC."
NOON = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def tiny_budget_at_noon(monkeypatch):
    """A 2,000-token budget, so the first answer (2,500) uses it up; the clock at 12:00 UTC."""
    monkeypatch.setattr(budget, "DAILY_TOKENS", 2000)
    monkeypatch.setattr(budget, "_now", lambda: NOON)


def test_second_question_gets_the_budget_message(client, owner, fake_model):
    assert ask(client, owner, "What does Session.mount do?").status_code == 200
    response = ask(client, owner, "What does Session.send do?")
    assert response.status_code == 429
    assert response.json()["detail"] == BUDGET_MESSAGE
    assert response.headers["retry-after"] == str(12 * 3600)  # until midnight UTC
    assert fake_model["model"] == 1


def test_stream_is_refused_too(client, owner, fake_model):
    stream(client, owner, "What does Session.mount do?")
    response, _ = stream(client, owner, "What does Session.send do?")
    assert response.status_code == 429
    assert fake_model["model"] == 1


def test_tokens_are_counted_from_both_endpoints(client, owner, fake_model, monkeypatch):
    monkeypatch.setattr(budget, "DAILY_TOKENS", 25000)
    ask(client, owner, "Question one?")
    stream(client, owner, "Question two?")
    assert budget.used_today(owner["user_id"]) == 5000


def test_cached_answers_are_free_even_over_budget(client, owner, fake_model):
    ask(client, owner, "What does Session.mount do?")
    response = ask(client, owner, "What does Session.mount do?")  # same question: a cache hit
    assert response.status_code == 200 and response.headers["x-cache"] == "HIT"
    assert budget.used_today(owner["user_id"]) == 2500


def test_budget_resets_the_next_utc_day(client, owner, fake_model, monkeypatch):
    ask(client, owner, "Question one?")
    assert ask(client, owner, "Question two?").status_code == 429
    monkeypatch.setattr(budget, "_now", lambda: NOON + timedelta(days=1))
    assert ask(client, owner, "Question two?").status_code == 200


def test_one_users_budget_does_not_affect_another(client, owner, fake_model, signup_and_login):
    from app.db import SessionLocal
    from app.models import Repo, User

    ask(client, owner, "Question one?")
    other = signup_and_login("b@example.com")
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="b@example.com").one()
        repo = Repo(user_id=user.id, name="psf/requests", url="https://github.com/psf/requests", commit_sha="b" * 40)
        db.add(repo)
        db.commit()
        repo_id = repo.id
    response = client.post("/ask", json={"repo_id": repo_id, "question": "Question one?"}, headers=other)
    assert response.status_code == 200


def test_redis_down_refuses_questions_that_need_the_model(client, owner, fake_model, redis_down):
    response = ask(client, owner)
    assert response.status_code == 503
    assert response.json()["detail"] == "Questions are paused for a moment. Try again shortly."
    assert fake_model["model"] == 0


def test_seconds_until_reset():
    assert budget.seconds_until_reset(datetime(2026, 12, 1, 23, 59, 30, tzinfo=timezone.utc)) == 30
    assert budget.seconds_until_reset(datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)) == 86400
