"""Step 8.4: one JSON log line per request, with timings and tokens on question requests."""

import json
import logging

import pytest

from app.request_log import JsonFormatter
from tests.test_answer_cache import ask, stream


@pytest.fixture
def request_lines(caplog):
    """Returns a function giving the fields of every request log line so far."""
    caplog.set_level(logging.INFO, logger="app")

    def lines():
        return [r.fields for r in caplog.records if r.name == "app.request"]

    return lines


def test_every_request_leaves_exactly_one_line(client, request_lines):
    client.get("/health")
    client.get("/no-such-path")
    lines = request_lines()
    assert [(l["method"], l["path"], l["status"]) for l in lines] == [
        ("GET", "/health", 200),
        ("GET", "/no-such-path", 404),
    ]
    assert all(isinstance(l["duration_ms"], int) for l in lines)


def test_request_id_is_in_the_line_and_the_response(client, request_lines):
    response = client.get("/health")
    assert response.headers["x-request-id"] == request_lines()[-1]["request_id"]


def test_authenticated_requests_carry_the_user_id(client, owner, request_lines):
    client.get("/repos", headers=owner["headers"])
    assert request_lines()[-1]["user_id"] == owner["user_id"]


def test_ask_line_has_timings_tokens_and_cache_miss(client, owner, fake_model, request_lines):
    ask(client, owner)
    line = request_lines()[-1]
    assert line["path"] == "/ask" and line["status"] == 200
    assert line["repo_id"] == owner["repo_id"]
    assert line["cache_hit"] is False and line["refused"] is False
    assert line["prompt_tokens"] == 2000 and line["completion_tokens"] == 500
    assert isinstance(line["retrieval_ms"], int) and isinstance(line["model_ms"], int)


def test_stream_line_has_first_token_time_and_covers_the_whole_stream(client, owner, fake_model, request_lines):
    stream(client, owner)
    line = request_lines()[-1]
    assert line["path"] == "/ask/stream" and line["cache_hit"] is False
    assert line["prompt_tokens"] == 2000 and line["completion_tokens"] == 500
    assert line["first_token_ms"] <= line["model_ms"]
    assert "retrieval_ms" in line and line["refused"] is False


def test_cache_hit_line_has_no_tokens(client, owner, fake_model, request_lines):
    ask(client, owner)
    ask(client, owner)
    line = request_lines()[-1]
    assert line["cache_hit"] is True
    assert "prompt_tokens" not in line and "model_ms" not in line


def test_lines_are_json(client, caplog):
    caplog.set_level(logging.INFO, logger="app")
    client.get("/health")
    record = [r for r in caplog.records if r.name == "app.request"][-1]
    line = json.loads(JsonFormatter().format(record))
    assert line["event"] == "request" and line["level"] == "INFO"
    assert line["path"] == "/health" and line["status"] == 200
    assert line["time"].endswith("+00:00")
