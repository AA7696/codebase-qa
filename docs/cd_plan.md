# Plan: continuous deployment by GitHub webhook

Status: approved with all recommended fixes and failure emails (2026-12-02); C1 in progress.

Decided with the owner (2026-12-02): every push to `master` whose CI passes (tests, eval gate,
web build) goes live automatically; images are **built on the server**, as in manual deploys;
the server is told by a **GitHub webhook** when CI finishes, as a Jenkins pipeline would be,
instead of checking GitHub on a schedule. Nothing opens new ports or stores keys in GitHub.

## How it works

```
push to master -> CI runs on GitHub -> CI finishes
  -> GitHub sends "workflow run completed" to https://codebase-qa.in/webhooks/deploy (signed)
  -> the API checks the signature and the event, then touches a trigger file
  -> a systemd path unit on the server sees the file and starts deploy/autodeploy.py
  -> the script asks GitHub itself whether CI passed for origin/master, then pulls and rebuilds
```

1. **Webhook (GitHub, set up once by you):** repository Settings -> Webhooks -> Add webhook.
   URL `https://codebase-qa.in/webhooks/deploy`, content type `application/json`, a new secret,
   event **Workflow runs** only.
2. **Receiver (`POST /webhooks/deploy` in the API):** the same HMAC check as the existing
   `/webhooks/github`, with its own secret `DEPLOY_WEBHOOK_SECRET`. It accepts only: event
   `workflow_run`, action `completed`, conclusion `success`, workflow file `.github/workflows/ci.yml`,
   triggered by a `push` to `master` of `AA7696/codebase-qa`. Anything else gets 202 "ignored";
   a bad signature gets 401; no secret configured gets 503 (so local development is unaffected).
   On success it writes the commit id to a trigger file and answers 202 at once. The API never
   runs Docker or git and gets no new powers beyond writing that one file.
3. **Trigger file:** a folder on the server (`~/codebase-qa-deploy/trigger`) mounted into the API
   container in `docker-compose.prod.yml` only, writable by the container's user (uid 10001).
   Caddy gets one more route: `/webhooks/deploy` goes to the API, like `/webhooks/github`.
4. **Path unit (systemd):** watches the trigger file and starts `codebase-qa-deploy.service`, a
   one-shot service running `deploy/autodeploy.py` as `ubuntu`.
5. **`deploy/autodeploy.py`** does not trust the webhook's content:
   - `git fetch origin master`; if `origin/master` is already running, stop;
   - ask GitHub's API for that commit's CI run: deploy only if it passed (still running: stop,
     its own webhook comes later; failed: never deployed);
   - `git merge --ff-only origin/master` (local changes or a diverged checkout: stop and log,
     nothing is overwritten);
   - `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build` (the
     `migrate` service applies new migrations first), then wait up to 60 s for
     `http://127.0.0.1:8000/health`, then `docker image prune -f` so old builds do not fill
     the disk;
   - if master moved again while building, go round once more;
   - write one line to `~/deploy-status`, for example
     `2026-12-02T14:03Z deployed 97ca828` or `2026-12-02T15:10Z FAILED build 1a2b3c4`.
   A lock (`flock`) stops two runs from overlapping.
6. **After the instance starts** (you stop it to save credits), the service also runs once at
   boot, so a push made while the server was off is deployed when it comes back.

So a forged or replayed webhook can at most make the server redeploy code that already passed
CI on master.

## Files

| File | What |
|---|---|
| `app/webhooks.py` | `POST /webhooks/deploy` (reusing `signature_is_valid`), with tests: good event, wrong branch, failed CI, other workflow, pull request, bad signature, no secret |
| `deploy/autodeploy.py` | the deploy steps (Python standard library, so it is unit-tested in CI); `DRY_RUN=1` prints the decision without pulling, building or emailing |
| `deploy/systemd/codebase-qa-deploy.{service,path,timer}` | systemd units: run as `ubuntu`, on the trigger file, at boot and hourly |
| `deploy/install-autodeploy.sh` | one-time install: makes the trigger folder, copies the units, enables them |
| `docker-compose.prod.yml`, `deploy/Caddyfile` | the trigger folder mount; the `/webhooks/deploy` route |
| `.env.example`, `deploy/README.md` | `DEPLOY_WEBHOOK_SECRET`, `ALERT_EMAIL`; how it works, how to watch, pause and redeliver; the migration rule |
| `.github/workflows/ci.yml` | migrations down to base and up again |

Watching it: `cat ~/deploy-status` (last result), `journalctl -u codebase-qa-deploy -f` (full
log), and on GitHub: Settings -> Webhooks -> Recent deliveries (each delivery and its answer,
with a **Redeliver** button). Pausing it: `sudo systemctl stop codebase-qa-deploy.path`.
`deploy/deploy.sh` stays as the manual fallback.

## Fixes for the limits (owner's choice, 2026-12-02: all recommendations, plus email on failure)

| Limit | Fix |
|---|---|
| A webhook missed while the site is down | Besides the run at boot, an **hourly safety-net run** of the same check (24 small checks a day; webhooks stay the normal path) |
| No automatic rollback | Before each deploy the running images are tagged `previous`. If the API or web app is not healthy within 90 s, the script puts the previous images and commit back, restarts them without running migrations, and records `ROLLED BACK new -> old`. A rolled-back commit is never retried |
| Migrations go live unseen | (a) when a deploy brings a new migration, `deploy/backup.sh` runs first and a failed backup stops the deploy; (b) CI runs every migration down and up again; (c) the runbook rule: migrations only add, removals come in a later release ("expand, then contract"), which keeps rollback safe |
| `.env` changed by hand | A **guard**: the names in the new commit's `.env.example` (uncommented lines) must all be in the server's `.env`; if not, nothing is deployed and the status says `WAITING: .env is missing NAME` (names only, values are never read) |
| A few seconds of downtime | Images are built before anything restarts, and **Caddy retries** a request for up to 30 s while the web app or API restarts, so visitors see a slow page instead of an error |
| Finding out about failures | An **email through Resend** to `ALERT_EMAIL` (set in the server's `.env`) when a build, backup, health check or rollback fails, or the `.env` guard blocks a deploy; once per commit. A failed CI is not emailed (GitHub already does) |

Still true: a missed webhook can wait up to an hour; secrets are still typed by hand; anyone who
can push to `master` can deploy (today only the owner).

## Steps (one commit each, as before)

1. **C1 (me):** the receiver and its tests, the script, the units, the install script, compose
   and Caddy changes, the runbook section. The script's decisions checked locally with
   `DRY_RUN=1`, including that `f322ffa` (a real commit whose CI failed today) is not deployed.
2. **C2 (you):** finish the OTP deploy (O4) by hand first. Then on the server: `git pull`, add
   `DEPLOY_WEBHOOK_SECRET` to `.env` (`openssl rand -hex 32`), `bash deploy/install-autodeploy.sh`,
   and one last manual `dc up -d --build` plus `dc restart caddy` (for the new mount and routes). Then add the webhook in
   GitHub with the same secret; GitHub's "ping" should show a green tick.
3. **C3 (together):** push a harmless commit (a NOTES.md line) and watch it go live within
   seconds of CI passing: Recent deliveries shows 202, `~/deploy-status` shows the commit.
