#!/usr/bin/env python3
"""Continuous deployment on the server (docs/cd_plan.md). Python standard library only.

Started by systemd: when the API writes the trigger file (GitHub's "CI finished" webhook), at
boot, and hourly as a safety net. It never trusts the webhook: it deploys origin/master only if
GitHub says that commit's CI passed for a push.

Each run: fetch -> CI passed? -> .env has every setting the new code needs? -> backup if there
is a new migration -> tag the running images "previous" -> fast-forward -> build and start ->
health check -> on failure put the previous images and commit back. One line goes to
~/deploy-status, and failures are emailed to ALERT_EMAIL through Resend.

    python3 deploy/autodeploy.py                 # what systemd runs
    DRY_RUN=1 python3 deploy/autodeploy.py       # only print the decision
    DRY_RUN=1 TARGET=f322ffa python3 deploy/autodeploy.py   # decide about another commit
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl  # Linux only; the tests also run on Windows
except ImportError:
    fcntl = None

HOME = Path.home()
REPO_DIR = Path(os.environ.get("REPO_DIR", HOME / "codebase-qa"))
STATE_DIR = Path(os.environ.get("STATE_DIR", HOME / "codebase-qa-deploy"))
STATUS_FILE = Path(os.environ.get("STATUS_FILE", HOME / "deploy-status"))
GITHUB_REPO = "AA7696/codebase-qa"
BRANCH = "master"
CI_WORKFLOW = "ci.yml"
COMPOSE = ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.prod.yml"]
IMAGES = ["codebase-qa-api", "codebase-qa-web"]
HEALTH_URLS = ["http://127.0.0.1:8000/health", "http://127.0.0.1:3000/"]
HEALTH_SECONDS = 90
MAX_ROUNDS = 3  # if master moves while deploying, go round again, at most this often
DEFAULT_FROM = "Codebase Q&A <no-reply@codebase-qa.in>"


class Stop(Exception):
    """End this run with a status line (and maybe an email)."""

    def __init__(self, status: str, email: str | None = None):
        super().__init__(status)
        self.status = status
        self.email = email


def env_names(text: str) -> set[str]:
    """The setting names in a .env-style file; commented lines do not count."""
    names = set()
    for line in text.splitlines():
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        if match:
            names.add(match.group(1))
    return names


def env_values(text: str) -> dict[str, str]:
    values = {}
    for line in text.splitlines():
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2).strip().strip('"').strip("'")
    return values


class Deployer:
    def __init__(self, dry_run: bool = False, target: str | None = None):
        self.dry_run = dry_run
        self.target_override = target

    # Outside world (replaced in tests)

    def run(self, *args: str, check: bool = True) -> str:
        result = subprocess.run(args, cwd=REPO_DIR, capture_output=True, text=True)
        if check and result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, args, result.stdout, result.stderr)
        return result.stdout.strip()

    def git(self, *args: str) -> str:
        return self.run("git", *args)

    def http_json(self, url: str) -> dict:
        request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "codebase-qa-autodeploy"})
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)

    def healthy(self) -> bool:
        deadline = time.monotonic() + HEALTH_SECONDS
        while time.monotonic() < deadline:
            try:
                if all(urllib.request.urlopen(url, timeout=5).status == 200 for url in HEALTH_URLS):
                    return True
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(3)
        return False

    def send_email(self, subject: str, text: str) -> None:
        settings = env_values(self.read_env())
        key, to = settings.get("RESEND_API_KEY"), settings.get("ALERT_EMAIL")
        if not key or not to:
            self.log("no email sent: RESEND_API_KEY or ALERT_EMAIL is not set")
            return
        body = json.dumps({"from": settings.get("EMAIL_FROM") or DEFAULT_FROM, "to": [to], "subject": subject, "text": text})
        request = urllib.request.Request(
            "https://api.resend.com/emails",
            data=body.encode(),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "codebase-qa-autodeploy"},
        )
        try:
            urllib.request.urlopen(request, timeout=20)
        except (urllib.error.URLError, OSError) as exc:
            self.log(f"email failed: {exc}")

    def read_env(self) -> str:
        path = REPO_DIR / ".env"
        return path.read_text() if path.exists() else ""

    def now(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")

    def log(self, message: str) -> None:
        print(message, flush=True)

    # State in STATE_DIR

    def state(self, name: str) -> str:
        path = STATE_DIR / name
        return path.read_text().strip() if path.exists() else ""

    def set_state(self, name: str, value: str) -> None:
        if not self.dry_run:
            (STATE_DIR / name).write_text(value + "\n")

    def add_to_list(self, name: str, sha: str) -> None:
        if not self.dry_run and sha not in self.state(name).split():
            with open(STATE_DIR / name, "a") as f:
                f.write(sha + "\n")

    # Decisions

    def ci_result(self, sha: str) -> str:
        """'success', 'failure' (any finished, not passed) or 'pending' (not finished or not started)."""
        url = (
            f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/{CI_WORKFLOW}/runs"
            f"?head_sha={sha}&event=push&branch={BRANCH}&per_page=5"
        )
        runs = self.http_json(url).get("workflow_runs", [])
        if not runs:
            return "pending"
        newest = max(runs, key=lambda r: r.get("run_number", 0))
        if newest.get("status") != "completed":
            return "pending"
        return "success" if newest.get("conclusion") == "success" else "failure"

    def missing_settings(self, sha: str) -> list[str]:
        needed = env_names(self.git("show", f"{sha}:.env.example"))
        return sorted(needed - env_names(self.read_env()))

    def changed(self, old: str, new: str, path: str) -> bool:
        return bool(self.git("diff", "--name-only", old, new, "--", path))

    def has_new_migration(self, old: str, new: str) -> bool:
        return self.changed(old, new, "migrations/versions")

    def restart_caddy_if_changed(self, old: str, new: str) -> None:
        # Caddy mounts the Caddyfile as a single file, so it only sees a new version after a restart.
        if self.changed(old, new, "deploy/Caddyfile"):
            self.run(*COMPOSE, "restart", "caddy", check=False)

    # One round

    def deploy_once(self) -> bool:
        """Returns True if a new commit was deployed (then the caller looks again)."""
        self.git("fetch", "--quiet", "origin", BRANCH)
        target = self.git("rev-parse", self.target_override or f"origin/{BRANCH}")
        current = self.state("deployed") or self.git("rev-parse", "HEAD")
        short = target[:7]
        if target == current:
            self.log(f"up to date at {short}")
            return False
        if target in self.state("bad").split():
            self.log(f"{short} failed before; waiting for a newer commit")
            return False

        ci = self.ci_result(target)
        if ci == "pending":
            raise Stop(f"WAITING for CI on {short}")
        if ci == "failure":
            self.add_to_list("bad", target)
            raise Stop(f"SKIPPED {short}: CI did not pass")  # GitHub already emails about failed CI

        missing = self.missing_settings(target)
        if missing:
            names = ", ".join(missing)
            raise Stop(
                f"WAITING: .env is missing {names} (needed by {short})",
                email=f"The new version {short} needs these settings in the server's .env: {names}. "
                "Add them, then run: sudo systemctl start codebase-qa-deploy",
            )

        if self.dry_run:
            migration = " (new migration: would back up first)" if self.has_new_migration(current, target) else ""
            raise Stop(f"DRY RUN: would deploy {short} over {current[:7]}{migration}")

        if self.run("git", "status", "--porcelain", "--untracked-files=no"):
            raise Stop("FAILED: the server's checkout has local changes; nothing deployed",
                       email="Deploy stopped: the server's checkout has local changes (git status).")

        if self.has_new_migration(current, target):
            try:
                self.run("bash", "deploy/backup.sh")
            except subprocess.CalledProcessError as exc:
                raise Stop(f"FAILED: backup before the migration in {short}; nothing deployed",
                           email=f"Deploy of {short} stopped: the backup before its migration failed.\n\n{exc.stderr[-2000:]}")

        for image in IMAGES:
            self.run("docker", "image", "tag", f"{image}:latest", f"{image}:previous", check=False)

        self.git("merge", "--ff-only", "--quiet", target)
        try:
            self.run(*COMPOSE, "up", "-d", "--build")
        except subprocess.CalledProcessError as exc:
            # Compose builds before replacing containers, so the old version is still running.
            self.git("reset", "--hard", "--quiet", current)
            self.add_to_list("bad", target)
            raise Stop(f"FAILED build of {short}; {current[:7]} still running",
                       email=f"Build of {short} failed; {current[:7]} is still running.\n\n{exc.stderr[-3000:]}")
        self.restart_caddy_if_changed(current, target)

        if not self.healthy():
            self.rollback(target, current)

        self.set_state("deployed", target)
        self.run("docker", "image", "prune", "-f", check=False)
        self.write_status(f"deployed {short}")
        return True

    def rollback(self, target: str, current: str) -> None:
        short, old = target[:7], current[:7]
        self.add_to_list("bad", target)
        self.git("reset", "--hard", "--quiet", current)
        for image in IMAGES:
            self.run("docker", "image", "tag", f"{image}:previous", f"{image}:latest", check=False)
        # --no-deps: do not run the old code's migrations against a schema the new code moved on.
        self.run(*COMPOSE, "up", "-d", "--no-deps", "api", "worker", "web", check=False)
        self.restart_caddy_if_changed(target, current)
        if self.healthy():
            raise Stop(f"ROLLED BACK {short} -> {old} (not healthy after start)",
                       email=f"{short} was not healthy after starting, so {old} was put back and is running.")
        raise Stop(f"FAILED: {short} not healthy and the rollback to {old} is not healthy either",
                   email=f"URGENT: {short} was not healthy, and after rolling back to {old} the site is still not healthy. Log in and check: docker compose ps")

    # Whole run

    def write_status(self, status: str) -> None:
        line = f"{self.now()} {status}"
        self.log(line)
        if not self.dry_run:
            STATUS_FILE.write_text(line + "\n")
            with open(STATE_DIR / "history.log", "a") as f:
                f.write(line + "\n")

    def main(self) -> int:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        lock = open(STATE_DIR / "lock", "w")
        if fcntl is not None:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.log("another deploy is running")
                return 0
        try:
            for _ in range(MAX_ROUNDS):
                if not self.deploy_once() or self.target_override:
                    break
        except Stop as stop:
            self.write_status(stop.status)
            if stop.email:
                self.notify_once(stop.status, f"Codebase Q&A deploy: {stop.status[:90]}", stop.email)
        except Exception as exc:  # anything unexpected: say so, and email once per kind of error
            status = f"FAILED: unexpected error {type(exc).__name__}: {exc}"
            self.write_status(status)
            self.notify_once(status, "Codebase Q&A deploy: unexpected error", status)
            return 1
        return 0

    def notify_once(self, key: str, subject: str, text: str) -> None:
        """Email about a problem once, not on every hourly run while it lasts."""
        key = " ".join(key.split())[:300]
        if self.dry_run or key in self.state("emailed").splitlines():
            return
        self.send_email(subject, text)
        with open(STATE_DIR / "emailed", "a") as f:
            f.write(key + "\n")


if __name__ == "__main__":
    sys.exit(Deployer(dry_run=os.environ.get("DRY_RUN") == "1", target=os.environ.get("TARGET")).main())
