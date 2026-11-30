"""One JSON log line per request (Step 8.4).

A pure ASGI middleware writes the line when the response has been sent completely, so a
streamed answer's duration covers the whole stream. Code handling the request adds fields
to that same line with add_fields() (user, repo, cache hit, timings, tokens). The fields live
in a dict held by a context variable; Starlette copies the context into worker threads, and
they all share that one dict, so additions from sync endpoints and streaming generators land.
"""

import contextvars
import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone

_fields: contextvars.ContextVar[dict | None] = contextvars.ContextVar("request_log_fields", default=None)
request_logger = logging.getLogger("app.request")


def add_fields(**fields) -> None:
    """Add fields to the current request's log line (ignored outside a request)."""
    current = _fields.get()
    if current is not None:
        current.update(fields)


class JsonFormatter(logging.Formatter):
    """One JSON object per line: time, level, event, then any extra fields."""

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        line.update(getattr(record, "fields", {}))
        if record.exc_info:
            line["error"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


def setup_logging() -> None:
    """Send the app's logs to stdout as JSON lines. Safe to call more than once."""
    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.INFO)
    if not any(getattr(h, "_json_handler", False) for h in app_logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        handler._json_handler = True  # type: ignore[attr-defined]
        app_logger.addHandler(handler)


class RequestLogMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex[:12]
        fields = {"request_id": request_id, "method": scope["method"], "path": scope["path"]}
        token = _fields.set(fields)
        start = time.perf_counter()
        state = {"status": 500, "logged": False}

        def write_line() -> None:
            if state["logged"]:
                return
            state["logged"] = True
            fields["status"] = state["status"]
            fields["duration_ms"] = round((time.perf_counter() - start) * 1000)
            request_logger.info("request", extra={"fields": dict(fields)})

        async def send_and_watch(message):
            if message["type"] == "http.response.start":
                state["status"] = message["status"]
                message.setdefault("headers", [])
                message["headers"] = [*message["headers"], (b"x-request-id", request_id.encode())]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                write_line()

        try:
            await self.app(scope, receive, send_and_watch)
        finally:
            write_line()  # also when the app raised, or the client went away mid-stream
            _fields.reset(token)
