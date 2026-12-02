# Codebase Q&A

[![CI](https://github.com/AA7696/codebase-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/AA7696/codebase-qa/actions/workflows/ci.yml)

Ask plain-English questions about a GitHub repository and get answers that cite the exact file
and lines they come from. The system indexes Python, JavaScript, TypeScript, Go and Java code
by function and class (and README and Markdown docs by heading), finds the
relevant code with hybrid (vector + keyword) search, and lets a model answer only from that
code, saying "I don't know" when the code does not contain the answer. A push to the
repository re-indexes only the code that changed.

**Live demo:** [codebase-qa.in](https://codebase-qa.in) (open sign-up with an emailed code; a read-only demo account is available on request).
**Demo video:** to be recorded.

## Measured, not promised

All figures come from a golden set of **66 questions about the
[requests](https://github.com/psf/requests) library** (57 answerable, 9 the repository cannot
answer), at commit `3c7baaa`. One question is 1.75 points of hit rate, and the search variants
below were chosen on these same questions, so small differences are within noise.

| Retrieval (top 5) | Hit@5 | Recall@5 | MRR@10 |
|---|---|---|---|
| Baseline: vector search on code only | 0.74 | 0.67 | 0.54 |
| + file and symbol name in the embedded text | 0.75 | 0.69 | 0.60 |
| + hybrid search (BM25 + vector, reciprocal rank fusion) | 0.79 | 0.71 | 0.62 |
| + cross-encoder reranker, top 10 | 0.86 | 0.76 | 0.77 |
| + long chunks embedded in pieces | 0.86 | 0.77 | 0.76 |
| New chunker, plus docstring chunks (final in-memory index) | 0.86 | 0.77 | 0.74 |
| **Service: hybrid search in Postgres (ts_rank + pgvector), no reranker** | **0.93** | **0.84** | **0.73** |

- **JavaScript:** on 22 questions about [express](https://github.com/expressjs/express) at
  commit `43fca52`, hybrid search in Postgres finds the right code in the top 5 for **0.91**
  (recall@5 0.89, MRR@10 0.77). The questions were written after seeing the chunks, so this is
  likely optimistic; one question is 4.5 points. CI gates both repositories.
- **Refusals:** all 9 unanswerable questions got "I don't know based on the retrieved code"
  (measured with the earlier script pipeline in Step 4, not yet re-run on the service).
- **Answer quality (LLM judge, 18 answers):** every answer faithful to the retrieved code;
  correct 14, partly correct 3, wrong 1. The judge is the same model as the generator, so treat
  it as a rough signal.
- **Answer cache (Redis):** a repeated question on the same commit drops from a median of
  9.2 s to 0.016 s (5 questions; only repeats benefit).
- **CI gate:** every push re-indexes requests at the golden commit and fails the build if
  hit@5 falls below 0.89 or recall@5 below 0.80. A deliberately broken version that used
  keyword search only (0.86 / 0.77 locally) turned the build red:
  [the failing run](https://github.com/AA7696/codebase-qa/actions/runs/46653605351).

## How it works

```mermaid
flowchart LR
    subgraph Indexing["Indexing (background)"]
        GH[GitHub repo] -->|clone / git push webhook| W[Worker]
        W -->|AST chunks: functions, classes, docstrings| E[Embed changed chunks only]
    end
    subgraph Answering["Answering (live)"]
        U[Browser] --> N[Next.js]
        N -->|httpOnly cookie, allowlisted proxy| A[FastAPI]
        A -->|cache hit| R[(Redis)]
        A -->|hybrid search + RRF| P[(Postgres + pgvector)]
        A -->|top chunks, cite by number| M[LLM]
        M -->|streamed answer, citations| U
    end
    E --> P
```

1. **Indexing.** Adding a repository queues a job; a separate worker clones it, splits every
   Python file with the `ast` module into one chunk per function, method and class (plus
   docstrings and module constants), JavaScript, TypeScript, Go and Java files the same way with
   tree-sitter, and Markdown docs by heading; it embeds them with `all-MiniLM-L6-v2` and stores
   them in Postgres. Documentation never displaces code from the top 5: when it ranks there, it is
   added as extra context. Re-indexing hashes each chunk and embeds only the ones whose text changed.
2. **Answering.** A question is embedded and searched two ways in the user's repository:
   pgvector similarity and Postgres full-text search, merged with reciprocal rank fusion. The
   top 5 chunks (plus any module constants they mention) go into a prompt that allows answers
   only from that code, with `[n]` citations. The answer streams back as server-sent events;
   each citation links to the exact lines on GitHub.
3. **Production guards.** Per-user isolation on every query, rate limits (10 questions/min per
   user, 5 logins and 10 sign-up or reset steps/min per IP), a daily token budget per user,
   sign-up with the email verified by a one-time code (also used for password reset), a
   read-only demo account, and one structured JSON log line per request with retrieval time,
   model time and tokens.
4. **Continuous deployment.** When CI passes on `master`, a GitHub webhook tells the server,
   which checks with GitHub that CI really passed, refuses to deploy if `.env` lacks a setting
   the new code needs, backs up the database before a new migration, rebuilds, health-checks,
   and rolls back to the previous images if the new version is unhealthy; failures are
   emailed. No polling: the server acts on the webhook, with a boot and hourly safety net
   (`docs/cd_plan.md`).

## Design decisions and trade-offs

- **AST chunks, not token windows.** A function cut in half cannot be cited or understood;
  chunking by `def`/`class` keeps every chunk a meaningful, citable unit with exact line numbers.
  Long functions are embedded in pieces so the model's 256-token limit does not hide their ends.
- **Hybrid search.** Vectors find code by meaning; keywords find exact identifiers like
  `Session.mount` that embeddings miss. Fusion beat either alone (keyword only: 0.86 hit@5).
- **No reranker in the service.** It added 4 questions in the in-memory pipeline but cost 2 in
  Postgres, where the first stage was already better. Revisit with a larger question set.
- **pgvector, not a separate vector database.** One database for users, jobs, chunks and
  vectors keeps isolation a `WHERE repo_id = …` and backups one dump. At 100x scale a dedicated
  store (and a GPU-served embedder) would be the first change.
- **A Postgres job queue.** Jobs are rows claimed with `SKIP LOCKED`; Redis holds only things
  that may be lost (cache, limits, budgets). Losing Redis degrades features, not data.
- **Model output is untrusted.** Answers come from a model reading someone else's code, so the
  frontend renders markdown without raw HTML or images and shows model-written links as text.

## Known failures

- Questions whose answer sits in a function that the retrieved code *calls* (relative redirect
  handling in `resolve_redirects`, SOCKS setup in `proxy_manager_for`): the model describes the
  caller accurately but misses the key code.
- Four questions still miss the top 5 (three at rank 6, one at rank 10), for example
  "Where is the Session class defined?" and "How does requests support SOCKS proxies?".
- Constants added as context are sometimes unrelated to the question.
- Five languages (Python, JavaScript, TypeScript, Go, Java) plus Markdown docs; Go and Java are
  checked on sample code and one repository each, not measured with a question set.
- Public GitHub repositories only, each question answered on its own (no memory).

## Run it locally

Requires Docker.

```bash
cp .env.example .env      # set POSTGRES_PASSWORD, OPENAI_API_KEY, OPENAI_MODEL, JWT_SECRET, RESEND_API_KEY
docker compose up -d --build
```
Open http://localhost:3000, sign up (the code arrives by email, sent through Resend), add a public GitHub repository and
ask a question once it shows as ready.

Development without Docker for the app (Python 3.10, Node 22; uncomment `DATABASE_URL` in `.env`):
```bash
docker compose up -d db redis
pip install --extra-index-url https://download.pytorch.org/whl/cpu torch==2.14.1+cpu
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app            # API on :8000
python -m app.worker            # indexing worker
cd web && npm ci && npm run dev # web app on :3000
pytest                          # 156 tests, uses a separate test database
python -m scripts.eval_ci --set requests   # retrieval evaluation (no model calls); --set express for JavaScript
```

## Stack

Python 3.10, FastAPI, SQLAlchemy, Alembic, Postgres 17 with pgvector, Redis 7, sentence-transformers
(CPU PyTorch), OpenAI API · Next.js 16, React 19, TypeScript, Tailwind 4 · Docker Compose, Caddy,
GitHub Actions.

## What I would add next

Tracing with Langfuse, reranking each chunk's best piece instead of the whole chunk, adding the
body of functions a retrieved chunk calls, a larger golden set, and saved conversations.
