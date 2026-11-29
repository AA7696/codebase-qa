import hashlib
import hmac
import json
import os
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv()
SECRET = os.environ["GITHUB_WEBHOOK_SECRET"]
URL = "http://127.0.0.1:8000/webhooks/github"


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def send(label, event, payload, signature="valid"):
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "X-GitHub-Event": event}
    if signature == "valid":
        headers["X-Hub-Signature-256"] = sign(body)
    elif signature == "wrong":
        headers["X-Hub-Signature-256"] = sign(body, "not-the-secret")
    request = urllib.request.Request(URL, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, text = response.status, response.read().decode()
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read().decode()
    print(f"{label:<42} -> {status} {text}")


repo = {"html_url": "https://github.com/psf/requests", "default_branch": "main"}
push = {"ref": "refs/heads/main", "repository": repo}

send("1. no signature", "push", push, signature="none")
send("2. wrong signature", "push", push, signature="wrong")
send("3. ping, valid signature", "ping", {"zen": "hi"})
send("4. push to another branch", "push", {"ref": "refs/heads/dev", "repository": repo})
send("5. unknown repo", "push", {"ref": "refs/heads/main", "repository": {**repo, "html_url": "https://github.com/nobody/nothing"}})
send("6. push to the default branch", "push", push)
send("7. same push again", "push", push)