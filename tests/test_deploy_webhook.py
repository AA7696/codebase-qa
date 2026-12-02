"""POST /webhooks/deploy: only a passed CI run for a push to master writes the trigger file."""

import copy
import hashlib
import hmac
import json

import pytest

SECRET = "test-deploy-secret"
SHA = "97ca828" + "0" * 33

PASSED_CI = {
    "action": "completed",
    "repository": {"full_name": "AA7696/codebase-qa"},
    "workflow_run": {
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_branch": "master",
        "conclusion": "success",
        "head_sha": SHA,
    },
}


@pytest.fixture
def trigger(tmp_path, monkeypatch):
    monkeypatch.setenv("DEPLOY_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("DEPLOY_TRIGGER_DIR", str(tmp_path))
    return tmp_path / "deploy"


def send(client, payload, event="workflow_run", secret=SECRET):
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    headers = {"X-GitHub-Event": event, "X-Hub-Signature-256": signature, "Content-Type": "application/json"}
    return client.post("/webhooks/deploy", content=body, headers=headers)


def with_run(**changes):
    payload = copy.deepcopy(PASSED_CI)
    payload["workflow_run"].update(changes)
    return payload


def test_passed_ci_on_master_writes_the_trigger(client, trigger):
    response = send(client, PASSED_CI)
    assert response.status_code == 202
    assert response.json() == {"status": "triggered", "commit": SHA}
    assert trigger.read_text() == SHA + "\n"


@pytest.mark.parametrize(
    "payload, reason",
    [
        (with_run(conclusion="failure"), "not success"),
        (with_run(conclusion="cancelled"), "not success"),
        (with_run(head_branch="feature"), "not master"),
        (with_run(event="pull_request"), "not push"),
        (with_run(path=".github/workflows/other.yml"), "not ci workflow"),
        ({**PASSED_CI, "action": "requested"}, "not completed"),
        ({**PASSED_CI, "repository": {"full_name": "someone/fork"}}, "not repository"),
    ],
)
def test_anything_else_is_ignored(client, trigger, payload, reason):
    response = send(client, payload)
    assert response.status_code == 202
    assert response.json() == {"status": "ignored", "reason": reason}
    assert not trigger.exists()


def test_other_events_are_ignored_and_ping_answers(client, trigger):
    assert send(client, {"zen": "hi"}, event="ping").json() == {"status": "pong"}
    assert send(client, PASSED_CI, event="push").json()["status"] == "ignored"
    assert not trigger.exists()


def test_a_bad_signature_is_refused(client, trigger):
    assert send(client, PASSED_CI, secret="wrong-secret").status_code == 401
    assert not trigger.exists()


def test_without_a_secret_the_webhook_is_off(client, trigger, monkeypatch):
    monkeypatch.delenv("DEPLOY_WEBHOOK_SECRET")
    assert send(client, PASSED_CI).status_code == 503
    assert not trigger.exists()


def test_a_malformed_payload_is_refused(client, trigger):
    assert send(client, {"action": "completed"}).status_code == 400
    assert send(client, with_run(head_sha="not-a-sha")).status_code == 400
    assert not trigger.exists()


def test_a_missing_trigger_folder_is_reported(client, trigger, monkeypatch, tmp_path):
    monkeypatch.setenv("DEPLOY_TRIGGER_DIR", str(tmp_path / "missing"))
    response = send(client, PASSED_CI)
    assert response.status_code == 503
    assert response.json()["detail"] == "Deploy trigger is not set up"
