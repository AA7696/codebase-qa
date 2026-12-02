import hashlib
import hmac
import json
import logging
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import IndexJob, Repo

load_dotenv()
logger = logging.getLogger("app")
router = APIRouter()

MAX_BODY_BYTES = 1_000_000


def signature_is_valid(secret: str, body: bytes, header: str | None) -> bool:
    if not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


async def raw_body(request: Request) -> bytes:
    return await request.body()


@router.post("/webhooks/github", status_code=202)
def github_webhook(request: Request, body: bytes = Depends(raw_body), db: Session = Depends(get_db)):
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=503, detail="Webhook is not configured")
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Payload too large")
    if not signature_is_valid(secret, body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=401, detail="Invalid signature")

    event = request.headers.get("X-GitHub-Event")
    if event == "ping":
        return {"status": "pong"}
    if event != "push":
        return {"status": "ignored", "event": event}

    try:
        payload = json.loads(body)
        html_url = payload["repository"]["html_url"]
        default_branch = payload["repository"]["default_branch"]
        ref = payload["ref"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=400, detail="Unexpected payload")
    if ref != f"refs/heads/{default_branch}":
        return {"status": "ignored", "reason": "not the default branch"}

    repos = db.scalars(select(Repo).where(func.lower(Repo.url) == html_url.lower())).all()
    queued = 0
    for repo in repos:
        busy = db.scalar(
            select(IndexJob).where(IndexJob.repo_id == repo.id, IndexJob.status.in_(["queued", "running"]))
        )
        if busy:
            continue
        db.add(IndexJob(user_id=repo.user_id, repo_id=repo.id, url=repo.url))
        queued += 1
    db.commit()
    logger.info("webhook: push to %s queued %s refresh jobs", html_url, queued)
    return {"status": "accepted", "jobs_queued": queued}

# Continuous deployment (docs/cd_plan.md): GitHub calls this when a CI run finishes. A passed CI
# run for a push to master makes the API write one trigger file; a systemd path unit on the
# server sees it and runs deploy/autodeploy.py, which checks with GitHub itself before deploying.
# The API never runs git or Docker.

DEPLOY_REPO = "AA7696/codebase-qa"
DEPLOY_BRANCH = "master"
CI_WORKFLOW_PATH = ".github/workflows/ci.yml"
SHA = re.compile(r"^[0-9a-f]{40}$")


def deploy_trigger_file() -> Path:
    return Path(os.environ.get("DEPLOY_TRIGGER_DIR", "/deploy-trigger")) / "deploy"


@router.post("/webhooks/deploy", status_code=202)
def deploy_webhook(request: Request, body: bytes = Depends(raw_body)):
    secret = os.environ.get("DEPLOY_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=503, detail="Deploy webhook is not configured")
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Payload too large")
    if not signature_is_valid(secret, body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=401, detail="Invalid signature")

    event = request.headers.get("X-GitHub-Event")
    if event == "ping":
        return {"status": "pong"}
    if event != "workflow_run":
        return {"status": "ignored", "reason": f"event {event}"}
    try:
        payload = json.loads(body)
        run = payload["workflow_run"]
        checks = {
            "repository": payload["repository"]["full_name"].lower() == DEPLOY_REPO.lower(),
            "completed": payload["action"] == "completed",
            "ci workflow": run["path"] == CI_WORKFLOW_PATH,
            "push": run["event"] == "push",
            "master": run["head_branch"] == DEPLOY_BRANCH,
            "success": run["conclusion"] == "success",
        }
        sha = run["head_sha"]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail="Unexpected payload")
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        return {"status": "ignored", "reason": f"not {failed[0]}"}
    if not isinstance(sha, str) or not SHA.match(sha):
        raise HTTPException(status_code=400, detail="Unexpected payload")

    try:
        deploy_trigger_file().write_text(sha + "\n")
    except OSError:
        logger.exception("deploy webhook: could not write the trigger file")
        raise HTTPException(status_code=503, detail="Deploy trigger is not set up")
    logger.info("deploy webhook: CI passed for %s, deploy triggered", sha[:7])
    return {"status": "triggered", "commit": sha}
