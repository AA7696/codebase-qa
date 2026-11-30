# Step 8 plan: caching, budgets, logging, Docker, CI, deployment

Status: draft for review. Nothing in it has been built yet.

This plan expands "Revised Step 8: order of work" from the design doc. It keeps that
section's order (frontend first) and adds an 8.0 that closes the doc's "Open checks"
before anything else starts.

Each part ends in a "done when" check that you run yourself. Each sub-part becomes one
commit, named as before, for example `Add rate limits with Redis (Step 8.2a)`. Nothing is
pushed without your go-ahead.

Wherever this plan needs a value or a choice I could not take from the doc or the code,
it says **Proposal**, and the same item appears in "Questions for you" at the end. None
of those proposals counts as decided until you answer.

## Where things stand (checked in the code, 2026-11-30)

- API: FastAPI in `app/main.py`. It has signup, login (JWT), `/me`, `GET /repos`,
  `POST /repos` (index by URL), `GET /jobs/{id}`, `POST /repos/{id}/refresh`, `/ask`,
  `/ask/stream` (SSE) and `/webhooks/github`.
- The job queue is a Postgres table (`index_jobs`) that `app/worker.py` polls every 2 seconds.
  Redis is not used anywhere yet.
- Retrieval in the service is hybrid search (ts_rank and vector, merged with RRF), with
  no reranker, plus constants added as context. The embedding model is all-MiniLM-L6-v2,
  loaded locally by both the API and the worker.
- `docker-compose.yml` runs only Postgres (pgvector/pgvector:pg17) and publishes host port 5433.
- The repo has no automated tests (no `tests/` folder, and pytest is not in `requirements.txt`).
  The checks so far are scripts in `scripts/`.
- `requirements.txt` lists packages with no version numbers.
- The model's token usage is not recorded anywhere.
- No frontend code exists yet. Node 22.21.1, npm 10.9.4, Docker 29.9.3 and Compose v5.7.1
  are installed.
- The golden set is `data/golden.csv`, built from requests at commit `3c7baaa0`. The last
  database evaluation scored 0.93 / 0.84 / 0.73 (hit@5 / recall@5 / MRR) on 57 answerable
  questions.

---

## 8.0 Close the open checks

| Sub-part | What happens | Done when |
|---|---|---|
| 8.0a | Add pytest and FastAPI's TestClient, plus a `tests/` folder that runs against a separate test database (**Proposal**: `codebase_qa_test` in the same Docker container, created by a fixture and migrated with Alembic) | `pytest` runs with one trivial test passing |
| 8.0b | An isolation test: user B gets an empty repo list, and a 404 from `/ask`, `/ask/stream`, `/jobs/{id}` and `/repos/{id}/refresh` for user A's repo and job | The test passes. It fails if the `user_id` filter is removed from one endpoint (tried once, then put back) |
| 8.0c | The seven webhook cases from `scripts/step7_webhook_test.py`, rewritten as tests: no signature, wrong signature, ping, a push to another branch, an unknown repo, a push to the default branch, and the same push again | All seven pass without a running server or network access |
| 8.0d | The Step 7.4 refresh tests, run by hand against a small test repo: a one-line change re-embeds one chunk, a deleted file removes its chunks, and running with no change re-embeds nothing | The results are written in NOTES.md, with the job summary for each case |
| 8.0e | Measure memory: with the API and the worker both running and one question answered, note each `python.exe` in Task Manager > Details (**you do this**; I'll give the exact steps) | Two numbers in NOTES.md and in the doc's "Memory is the main sizing risk" |
| 8.0f | Check by hand the claim that HTTPDigestAuth resets a counter on a redirect, against `auth.py` | Verdict and line numbers in NOTES.md |

## 8.1 Frontend (F1 to F6 from the doc)

The frontend needs four backend changes first, so they come in as 8.1a.

| Sub-part | What happens | Done when |
|---|---|---|
| 8.1a | Backend: `GET /repos` adds url, commit_sha, chunk count and created_at. `GET /jobs` lists the user's last 20 jobs. `JobOut` adds created_at and finished_at. `DELETE /repos/{id}` returns 204. Each change gets an isolation test like 8.0b | Tests pass, and a second user cannot list, read or delete the first user's data |
| 8.1b (F1) | A Next.js app in `web/` with TypeScript, Tailwind, Radix, fonts from npm and light and dark themes, set up as the doc's "Stack" section describes | The base page renders in both themes |
| 8.1c (F2) | Landing page: hero with the citation highlight, the three steps, "measured, not promised" with the figures from one config file, and the limits | Reads well at phone and desktop widths, and hovering a chip moves the highlight |
| 8.1d (F3) | `/api/auth/login`, `/signup` and `/logout` set or clear the httpOnly cookie. `/api/proxy/[...path]` forwards only the allowlist, checks Origin and passes streams through | Login works, `document.cookie` cannot see the token, and a wrong password shows a clear message |
| 8.1e (F4) | Dashboard: repository rows, "Add repository" with job polling, the activity list, refresh and delete | Adding requests shows the job reach done, then a row appears. Refresh and delete work |
| 8.1f (F5) | Chat screen with the seven stages from the doc's table, citation chips, the sources column and Stop and Retry | Streaming matches `scripts/step6_stream_test.py`, and each citation opens the right lines on GitHub |
| 8.1g (F6) | Polish: focus states, keyboard use, reduced motion, not-found and error pages | Checked once by hand with the keyboard only |

**Proposal** for deleting a repo while it is being indexed: refuse with 409. Otherwise a
running job could write chunks for a repo that no longer exists.

## 8.2 Redis: rate limits and an answer cache

| Sub-part | What happens | Done when |
|---|---|---|
| 8.2a | Add a `redis` service (redis:7) to compose, the `redis` Python package and a small `app/cache.py` that wraps it (the doc's rule: one file per external service) | The API connects at startup and `/health` reports Redis as up |
| 8.2b | Rate limits as a fixed window counter in Redis (INCR plus EXPIRE). **Proposal**: 10 questions per minute per user on `/ask` and `/ask/stream`, and 5 attempts per minute per IP on `/login` and `/signup`. Over the limit returns 429 with a Retry-After header | A test sends 11 questions in a burst and the 11th gets 429 |
| 8.2c | Answer cache. The key is a hash of repo_id, the repo's commit_sha and the question after trimming, lowercasing and collapsing spaces. The value is the answer, the sources and the refused flag. A new commit changes the key, so stale answers are never served. Repos with no commit_sha are not cached, and errors are never cached. On a hit, `/ask/stream` sends the same events (sources, then the whole text as one token event, then done) | A repeated question returns in under 100 ms and is marked as a cache hit in the log. A refresh to a new commit misses |
| 8.2d | Measure: median and p95 latency for 10 questions asked twice, uncached and then cached | The "+ Redis cache" row of the ablation table is filled in |

Questions for this part: the limits, the cache lifetime (**Proposal**: 24 hours), whether
refusals are cached (**Proposal**: yes, because they cost the same tokens), and what
happens when Redis is down (**Proposal**: questions still work without the cache and
without limits, and a warning is logged).

## 8.3 Daily token budget and controlled sign-up

| Sub-part | What happens | Done when |
|---|---|---|
| 8.3a | Record tokens for every model call. The non-streaming call reads `response.usage`. The streaming call asks for usage with `stream_options={"include_usage": True}` and reads it from the last event | Each answer's prompt and completion tokens appear in the log |
| 8.3b | A daily budget for each user, checked before the model is called. Over the budget returns 429 with "You have used today's question budget. It resets at 00:00 UTC." **Proposal**: count in Redis under a key per user and day that expires after 48 hours, with a budget of 50,000 tokens a day (about 20 questions at the measured ~2,500 each) | A test with a tiny budget gets the message on its second question |
| 8.3c | Sign-up control: an `INVITE_CODE` setting that `/signup` requires, a demo account created by a script, or both (**your choice**) | Sign-up without the code gets 403, with the code it works |

## 8.4 Logging and metrics

| Sub-part | What happens | Done when |
|---|---|---|
| 8.4a | A middleware writes one JSON log line per request: time, method, path, status, duration_ms, user_id and a request id. Standard library only, no new package | Every request leaves exactly one line |
| 8.4b | Question requests add retrieval_ms, model_ms, first_token_ms (streaming), prompt_tokens, completion_tokens, cache_hit and refused to that same line | One `/ask/stream` request shows all the fields |

As the doc says, Langfuse happens only if time allows. **Proposal**: leave it out of this
plan, and mention it in the README's "what I would add next".

## 8.5 Docker for everything

| Sub-part | What happens | Done when |
|---|---|---|
| 8.5a | Pin `requirements.txt` to the versions installed now, so images are reproducible | A fresh venv from the file passes the tests |
| 8.5b | One Python image for the API and the worker (same code, different command). It has git (for cloning), CPU-only PyTorch (**Proposal**: much smaller than the default build, and the server has no GPU) and the embedding model downloaded at build time, so it starts without the internet. A `.dockerignore` keeps out `.env`, `.venv`, `data/` and `web/` | The image builds, and a container answers `/health` |
| 8.5c | A `web/` image using Next.js standalone output | The container serves the landing page |
| 8.5d | `docker-compose.yml` runs db, redis, migrate (`alembic upgrade head`, runs once), api, worker and web. Only web and api publish ports. A `docker-compose.override.yml` for local use keeps 5433 for the scripts in `scripts/` | `docker compose up --build` starts everything, a question works in the browser, and `docker compose -f docker-compose.yml config` shows no db or redis port |
| 8.5e | Measure memory again, in containers this time (`docker stats`) | Numbers in NOTES.md, used to choose the server size in 8.7 |

## 8.6 CI with GitHub Actions

| Sub-part | What happens | Done when |
|---|---|---|
| 8.6a | Workflow `.github/workflows/ci.yml`, run on every push and pull request. Services: pgvector/pgvector:pg17 and redis:7. Steps: install the pinned requirements with CPU-only PyTorch, cache the Hugging Face model, run the migrations, then `pytest` | The workflow is green on GitHub |
| 8.6b | `scripts/eval_ci.py`: clones requests at commit `3c7baaa0` (the commit the golden set was written against), indexes it with `app.indexing.add_repo` as a CI user, and runs the service's `hybrid_search` over the 57 answerable questions. It prints hit@5, recall@5 and MRR and exits with code 1 if any falls below the values in `eval_thresholds.json`. No model calls, so no OpenAI key in CI | Locally it prints 0.93 / 0.84 / 0.73 (or explains any difference) |
| 8.6c | Add the eval as a CI job after the tests | Green on main |
| 8.6d | Proof: a throwaway branch that breaks retrieval (for example, keyword search only) | That branch's run is red because of the eval, and its link goes in the README |

**Proposal** for thresholds: hit@5 0.89 and recall@5 0.80, so CI fails when roughly two
or more questions drop. One question is 1.75 points, so a stricter gate would fail on noise.

## 8.7 Deployment (option A: one VM with Docker Compose behind Caddy)

Steps marked **you** need your accounts or your money.

| Sub-part | What happens | Done when |
|---|---|---|
| 8.7a | **You**: rent a Linux VM sized from the 8.5e numbers, buy or choose a domain, and point an A record at the VM. Add SSH keys, ufw allowing only 22, 80 and 443, and unattended security updates (I write the commands, you run them) | `ssh` works and `ufw status` shows three open ports |
| 8.7b | A `docker-compose.prod.yml` adds Caddy: the domain goes to web:3000, and `/webhooks/github` goes to api:8000. Caddy gets the HTTPS certificate on its own | `https://<domain>` loads with a valid certificate |
| 8.7c | Secrets live in a `.env` on the server, never in git: the JWT secret, webhook secret, OpenAI key, database password and invite code. **You**: set a spending limit in the OpenAI account | Checked by `git grep` and by a look at the server's file permissions |
| 8.7d | A deploy script: `ssh`, `git pull`, then `docker compose ... up -d --build` | One command updates the live site |
| 8.7e | A daily `pg_dump` from cron, stored off the server (**where is your choice**), plus one restore tried for real | A dump restores into an empty database |
| 8.7f | The demo: index requests for the demo account, and **you** point a test repo's GitHub webhook at the live URL | The whole flow works on the public URL, and a push re-indexes |

The doc's "Before it is public" checklist becomes this part's final check, item by item.

## 8.8 README

The doc's README checklist: description and demo link, architecture diagram, data flow,
the ablation table with measured numbers only (from NOTES.md, including the Redis row),
design decisions and tradeoffs, known failures (rows 31 and 46 among them), local setup
with one command, the CI badge and the link to the red run. **You** record the
2-minute demo video. I can write the script for it.

Done when: someone who has never seen the project can run it locally from the README alone.
**Proposal**: you test that on a fresh clone in a new folder.

---

## Questions for you

Answer these before 8.0 starts. Items marked "later" can wait until their part begins.

1. **Test database (8.0a)**: a separate `codebase_qa_test` database in the same container, recreated for each test run?
2. **Repo delete during indexing (8.1a)**: refuse with 409?
3. **Frontend folder (8.1b)**: `web/` at the repo root?
4. **Rate limits (8.2b)**: 10 questions per minute per user, and 5 login or sign-up attempts per minute per IP?
5. **Cache (8.2c)**: 24-hour lifetime, refusals cached too?
6. **Redis down (8.2)**: questions keep working without the cache and limits, or fail with 503?
7. **Budget (8.3b)**: 50,000 tokens a day per user, counted in Redis (lost if Redis restarts) or in a Postgres table (survives restarts)?
8. **Sign-up (8.3c)**: invite code, demo account, or both?
9. **Langfuse (8.4)**: leave it out?
10. **CPU-only PyTorch in Docker and CI (8.5b)**: agreed? The embeddings should come out the same, and the 8.6b eval checks that.
11. **CI thresholds (8.6b)**: hit@5 0.89 and recall@5 0.80? Also, is `AA7696/codebase-qa` public? Actions minutes are free only for public repos.
12. **Later (8.7)**: which VM provider, and do you already own a domain?
13. **Later (8.7e)**: where should backups go (another provider's object storage, your own machine, something else)?
14. **Design doc**: once you approve this plan, should I replace the doc's "Revised Step 8" table with a short summary that links to this file, or leave the doc alone?
