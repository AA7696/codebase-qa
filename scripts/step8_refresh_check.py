"""Step 8.0d: the Step 7.4 refresh checks, by hand, against the running API and worker.

Usage (API and worker must be running):
    python scripts/step8_refresh_check.py add https://github.com/owner/name
    python scripts/step8_refresh_check.py refresh owner/name

The password comes from TEST_PASSWORD if it is set, otherwise it is asked for (not shown).
"""

import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Chunk, Repo

BASE = "http://127.0.0.1:8000"
EMAIL = os.environ.get("TEST_EMAIL", "test@example.com")
TIMEOUT_SECONDS = 600


def call(method: str, path: str, token: str | None = None, body: dict | None = None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as err:
        return err.code, json.load(err)


def login() -> str:
    password = os.environ.get("TEST_PASSWORD") or getpass.getpass(f"Password for {EMAIL}: ")
    form = urllib.parse.urlencode({"username": EMAIL, "password": password}).encode()
    request = urllib.request.Request(BASE + "/login", data=form)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)["access_token"]
    except urllib.error.HTTPError as err:
        sys.exit(f"Login failed: {err.code} {err.read().decode()}")


def wait_for(job: dict, token: str) -> dict:
    start = time.monotonic()
    while job["status"] in ("queued", "running"):
        if time.monotonic() - start > TIMEOUT_SECONDS:
            sys.exit(f"Job {job['id']} still {job['status']} after {TIMEOUT_SECONDS} s. Is the worker running?")
        time.sleep(2)
        _, job = call("GET", f"/jobs/{job['id']}", token)
    print(f"job {job['id']}: {job['status']} after {time.monotonic() - start:.0f} s")
    print(f"  summary: {job['summary']}")
    if job["error"]:
        print(f"  error:   {job['error']}")
    return job


def show_repo(repo_id: int) -> None:
    with SessionLocal() as db:
        repo = db.get(Repo, repo_id)
        chunks = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.repo_id == repo_id))
        files = db.scalar(select(func.count(func.distinct(Chunk.file))).where(Chunk.repo_id == repo_id))
    print(f"  repo {repo.id} {repo.name}: commit {repo.commit_sha[:7]}, {chunks} chunks in {files} files")


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] not in ("add", "refresh"):
        sys.exit(__doc__)
    action, target = sys.argv[1], sys.argv[2]
    token = login()

    if action == "add":
        status, job = call("POST", "/repos", token, {"url": target})
    else:
        _, repos = call("GET", "/repos", token)
        match = [r for r in repos if r["name"].lower() == target.lower()]
        if not match:
            sys.exit(f"No repo named {target}. Yours: {[r['name'] for r in repos]}")
        status, job = call("POST", f"/repos/{match[0]['id']}/refresh", token)
    if status != 202:
        sys.exit(f"{status}: {job}")

    job = wait_for(job, token)
    if job["repo_id"] is not None:
        show_repo(job["repo_id"])


if __name__ == "__main__":
    main()
