import json
import os
import time
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8000"
EMAIL = os.environ["TEST_EMAIL"]
PASSWORD = os.environ["TEST_PASSWORD"]
QUESTION = "How does requests handle redirects?"


def post_json(path, payload, token):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    return urllib.request.urlopen(req, timeout=120)


login = urllib.request.Request(
    BASE + "/login",
    data=urllib.parse.urlencode({"username": EMAIL, "password": PASSWORD}).encode(),
)
token = json.load(urllib.request.urlopen(login))["access_token"]
payload = {"repo_id": 1, "question": QUESTION}

start = time.time()
with post_json("/ask", payload, token) as resp:
    body = json.load(resp)
print(f"/ask without streaming: full answer after {time.time() - start:.1f} s, {len(body['answer'])} characters")

print()
print("/ask/stream:")
start = time.time()
first_token = None
pieces = 0
with post_json("/ask/stream", payload, token) as resp:
    for raw in resp:
        line = raw.decode().strip()
        if not line.startswith("data: "):
            continue
        event = json.loads(line[len("data: "):])
        if event["type"] == "sources":
            print(f"  sources arrived after {time.time() - start:.1f} s ({len(event['sources'])} sources)")
        elif event["type"] == "token":
            if first_token is None:
                first_token = time.time() - start
                print(f"  first words after {first_token:.1f} s:")
            pieces += 1
            print(event["text"], end="", flush=True)
        elif event["type"] == "done":
            print()
            print(f"  finished after {time.time() - start:.1f} s, {pieces} pieces, refused={event['refused']}")
        elif event["type"] == "error":
            print("\n  ERROR event:", event["message"])