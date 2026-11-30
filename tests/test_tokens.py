"""Step 8.3a: every model answer logs its prompt and completion tokens."""

import logging

from tests.test_answer_cache import ask, stream


def test_ask_logs_tokens(client, owner, fake_model, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        ask(client, owner)
    assert "ask: tokens prompt=2000 completion=500" in caplog.text


def test_stream_logs_tokens(client, owner, fake_model, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        stream(client, owner)
    assert "ask/stream: tokens prompt=2000 completion=500" in caplog.text


def test_cache_hit_logs_no_tokens(client, owner, fake_model, caplog):
    ask(client, owner)
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="app"):
        ask(client, owner)
    assert "tokens prompt=" not in caplog.text
    assert "cache hit" in caplog.text
