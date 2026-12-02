"""deploy/autodeploy.py with git, Docker, GitHub and email replaced by a fake server."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("autodeploy", Path(__file__).parents[1] / "deploy" / "autodeploy.py")
autodeploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(autodeploy)

OLD = "a" * 40
NEW = "b" * 40
EXAMPLE = "# comment\nPOSTGRES_PASSWORD=x\nRESEND_API_KEY=\n# ALERT_EMAIL=you@example.com\n"
SERVER_ENV = "POSTGRES_PASSWORD=secret\nRESEND_API_KEY=re_test\nALERT_EMAIL=owner@example.com\n"


class FakeServer(autodeploy.Deployer):
    def __init__(self, dry_run=False):
        super().__init__(dry_run=dry_run)
        self.target = NEW
        self.head = OLD
        self.ci = {"status": "completed", "conclusion": "success"}
        self.example = EXAMPLE
        self.env = SERVER_ENV
        self.migration = False
        self.caddyfile = False
        self.dirty = False
        self.fail = set()  # "build", "backup"
        self.health = [True]
        self.commands = []
        self.emails = []

    def run(self, *args, check=True):
        self.commands.append(" ".join(args))
        if args[:2] == ("git", "rev-parse"):
            return self.target if args[2].startswith("origin/") else self.head
        if args[:2] == ("git", "show"):
            return self.example
        if args[:2] == ("git", "diff"):
            if args[-1] == "deploy/Caddyfile":
                return "deploy/Caddyfile" if self.caddyfile else ""
            return "migrations/versions/x.py" if self.migration else ""
        if args[:2] == ("git", "status"):
            return " M app/main.py" if self.dirty else ""
        if args[:2] == ("git", "merge"):
            self.head = args[-1]
        if args[:3] == ("git", "reset", "--hard"):
            self.head = args[-1]
        if "--build" in args and "build" in self.fail:
            raise subprocess.CalledProcessError(1, args, "", "build error")
        if args[-1] == "deploy/backup.sh" and "backup" in self.fail:
            raise subprocess.CalledProcessError(1, args, "", "pg_dump error")
        return ""

    def http_json(self, url):
        assert f"head_sha={self.target}" in url and "event=push" in url and "branch=master" in url
        return {"workflow_runs": [] if self.ci is None else [{"run_number": 7, **self.ci}]}

    def healthy(self):
        return self.health.pop(0)

    def send_email(self, subject, text):
        self.emails.append((subject, text))

    def read_env(self):
        return self.env

    def now(self):
        return "2026-12-02T14:03Z"

    def ran(self, fragment):
        return [c for c in self.commands if fragment in c]


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(autodeploy, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(autodeploy, "STATUS_FILE", tmp_path / "deploy-status")
    return tmp_path


def status(state):
    return (state / "deploy-status").read_text().strip()


def deployed(state):
    path = state / "state" / "deployed"
    return path.read_text().strip() if path.exists() else ""


def test_a_passed_commit_is_deployed(state):
    server = FakeServer()
    assert server.main() == 0
    assert status(state) == "2026-12-02T14:03Z deployed bbbbbbb"
    assert deployed(state) == NEW
    assert server.head == NEW
    assert server.ran("docker image tag codebase-qa-api:latest codebase-qa-api:previous")
    assert server.ran("docker image tag codebase-qa-web:latest codebase-qa-web:previous")
    assert server.ran("up -d --build")
    assert server.ran("docker image prune -f")
    assert not server.ran("backup.sh")
    assert server.emails == []
    # The next run finds nothing new.
    assert FakeServer().main() == 0
    assert "deployed bbbbbbb" in status(state)


def test_nothing_happens_when_up_to_date(state):
    server = FakeServer()
    server.target = OLD
    server.main()
    assert not server.ran("merge") and not server.ran("compose")
    assert not (state / "deploy-status").exists()


def test_it_waits_while_ci_runs_or_has_not_started(state):
    for ci in ({"status": "in_progress", "conclusion": None}, None):
        server = FakeServer()
        server.ci = ci
        server.main()
        assert status(state).endswith("WAITING for CI on bbbbbbb")
        assert not server.ran("merge")
    assert deployed(state) == ""


def test_a_commit_whose_ci_failed_is_never_deployed(state):
    server = FakeServer()
    server.ci = {"status": "completed", "conclusion": "failure"}
    server.main()
    assert status(state).endswith("SKIPPED bbbbbbb: CI did not pass")
    assert not server.ran("merge") and server.emails == []  # GitHub already emails about CI
    again = FakeServer()  # later runs do not even ask GitHub again
    again.http_json = lambda url: pytest.fail("asked GitHub again")
    again.main()


def test_a_missing_setting_blocks_the_deploy_and_emails_once(state):
    server = FakeServer()
    server.example = EXAMPLE + "DEPLOY_WEBHOOK_SECRET=\n"
    server.main()
    assert status(state).endswith("WAITING: .env is missing DEPLOY_WEBHOOK_SECRET (needed by bbbbbbb)")
    assert not server.ran("merge")
    assert len(server.emails) == 1 and "DEPLOY_WEBHOOK_SECRET" in server.emails[0][1]
    again = FakeServer()
    again.example = server.example
    again.main()
    assert again.emails == []  # not again on the hourly run


def test_commented_settings_are_optional():
    assert autodeploy.env_names(EXAMPLE) == {"POSTGRES_PASSWORD", "RESEND_API_KEY"}


def test_a_new_migration_is_backed_up_first(state):
    server = FakeServer()
    server.migration = True
    server.main()
    commands = server.commands
    backup = commands.index("bash deploy/backup.sh")
    assert backup < commands.index(server.ran("merge")[0]) < commands.index(server.ran("up -d --build")[0])
    assert "deployed bbbbbbb" in status(state)


def test_caddy_restarts_only_when_the_caddyfile_changed(state):
    server = FakeServer()
    server.main()
    assert not server.ran("restart caddy")
    (state / "state" / "deployed").unlink()
    server = FakeServer()
    server.caddyfile = True
    server.main()
    assert server.ran("restart caddy")


def test_a_failed_backup_stops_the_deploy(state):
    server = FakeServer()
    server.migration = True
    server.fail = {"backup"}
    server.main()
    assert "FAILED: backup before the migration in bbbbbbb" in status(state)
    assert not server.ran("merge")
    assert "pg_dump error" in server.emails[0][1]


def test_a_failed_build_keeps_the_old_version(state):
    server = FakeServer()
    server.fail = {"build"}
    server.main()
    assert status(state).endswith("FAILED build of bbbbbbb; aaaaaaa still running")
    assert server.head == OLD  # the checkout matches what is running again
    assert deployed(state) == ""
    assert "build error" in server.emails[0][1]
    assert (state / "state" / "bad").read_text().split() == [NEW]


def test_an_unhealthy_version_is_rolled_back(state):
    server = FakeServer()
    server.health = [False, True]
    server.main()
    assert status(state).endswith("ROLLED BACK bbbbbbb -> aaaaaaa (not healthy after start)")
    assert server.head == OLD
    assert server.ran("docker image tag codebase-qa-api:previous codebase-qa-api:latest")
    assert server.ran("up -d --no-deps api worker web")  # no migrations on the way back
    assert deployed(state) == ""
    assert "aaaaaaa was put back" in server.emails[0][1]


def test_a_failed_rollback_sends_an_urgent_email(state):
    server = FakeServer()
    server.health = [False, False]
    server.main()
    assert "rollback to aaaaaaa is not healthy either" in status(state)
    assert server.emails[0][1].startswith("URGENT")


def test_local_changes_on_the_server_stop_the_deploy(state):
    server = FakeServer()
    server.dirty = True
    server.main()
    assert "local changes" in status(state)
    assert not server.ran("merge")


def test_dry_run_only_prints(state, capsys):
    server = FakeServer(dry_run=True)
    server.migration = True
    server.main()
    assert "DRY RUN: would deploy bbbbbbb over aaaaaaa (new migration: would back up first)" in capsys.readouterr().out
    assert not server.ran("merge") and not server.ran("compose") and not server.ran("backup")
    assert not (state / "deploy-status").exists()


def test_an_unexpected_error_is_reported_once(state):
    class Broken(FakeServer):
        def http_json(self, url):
            raise OSError("network down")

    first, second = Broken(), Broken()
    assert first.main() == 1
    assert "unexpected error OSError: network down" in status(state)
    second.main()
    assert len(first.emails) == 1 and second.emails == []
