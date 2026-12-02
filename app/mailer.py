"""Sending email through Resend (https://resend.com), the only module that talks to it.

Settings: RESEND_API_KEY (without it, sign-up and password reset are closed) and EMAIL_FROM.
Tests replace _deliver, so they never send anything.
"""

import logging
import os

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("app")

RESEND_URL = "https://api.resend.com/emails"
DEFAULT_FROM = "Codebase Q&A <no-reply@codebase-qa.in>"
TIMEOUT_SECONDS = 10


class EmailError(Exception):
    """The email could not be sent (no key, Resend down or refusing)."""


def is_configured() -> bool:
    return bool(os.environ.get("RESEND_API_KEY", "").strip())


# What each purpose's email says. The code is only in the body, never in the subject.
MESSAGES = {
    "signup": (
        "Your Codebase Q&A verification code",
        "Your Codebase Q&A verification code is:",
        "If you did not try to sign up, ignore this email.",
    ),
    "reset": (
        "Reset your Codebase Q&A password",
        "Your code to reset your Codebase Q&A password is:",
        "If you did not ask to reset your password, ignore this email; your password stays the same.",
    ),
}


def build_code_email(to: str, purpose: str, code: str, minutes: int) -> dict:
    """The Resend request body for a code email (plain text and simple HTML)."""
    subject, intro, ignore = MESSAGES[purpose]
    expiry = f"It expires in {minutes} minutes."
    text = f"{intro}\n\n{code}\n\n{expiry}\n\n{ignore}\n"
    html = (
        '<div style="font-family:system-ui,sans-serif;font-size:16px;line-height:1.5;color:#1a1a1a">'
        f"<p>{intro}</p>"
        f'<p style="font-size:28px;font-weight:600;letter-spacing:6px;margin:16px 0">{code}</p>'
        f"<p>{expiry}</p>"
        f'<p style="color:#666">{ignore}</p>'
        "</div>"
    )
    return {
        "from": os.environ.get("EMAIL_FROM", "").strip() or DEFAULT_FROM,
        "to": [to],
        "subject": subject,
        "text": text,
        "html": html,
    }


def _deliver(payload: dict) -> None:
    """POST one email to Resend. Raises EmailError on any failure."""
    key = os.environ.get("RESEND_API_KEY", "").strip()
    if not key:
        raise EmailError("RESEND_API_KEY is not set")
    try:
        response = httpx.post(
            RESEND_URL,
            json=payload,
            headers={"Authorization": f"Bearer {key}"},
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        logger.warning("email: could not reach Resend (%s)", type(exc).__name__)
        raise EmailError("could not reach Resend") from exc
    if response.status_code >= 300:
        # Resend's error body names the problem (for example an unverified domain); it holds no secrets.
        logger.warning("email: Resend refused with %s: %s", response.status_code, response.text[:300])
        raise EmailError(f"Resend answered {response.status_code}")


def send_code(to: str, purpose: str, code: str, minutes: int) -> None:
    _deliver(build_code_email(to, purpose, code, minutes))
