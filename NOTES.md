# Known retrieval failures (fix in Step 5, measure first)

1. "Where are cookies stored in a session?" misses Session.__init__.
   Cause: all-MiniLM-L6-v2 reads only the first 256 tokens; Session.__init__ has
   677 and the cookies line is near the end. 65 of 287 chunks are longer than 256.
2. "How does requests handle redirects?" ranks resolve_redirects 5th, below weaker chunks.
3. Tiny chunks (4 to 5 lines, like HTTPBasicAuth) score high even when they only match on keywords.

# Step 3 observations

- The LLM sees the top 5 chunks, so a chunk ranked 5th (resolve_redirects) still produced a good answer.
- Cookies question answered correctly even though Session.__init__ was missed: the class header chunk saved it. Retrieval failure != answer failure; Step 4 must score both.
- Refusal worked on the GraphQL question (only 1 example so far).
- The redirects answer was 13 bullets and 3243 tokens: correct but verbose. Consider a "be concise" instruction later.

# Step 3 results

- Citation checker works: all cited numbers were real chunks. It checks existence only, not whether the chunk supports the claim.
- GraphQL question: correct refusal ("I don't know based on the retrieved code").
- FAILURE: "What does Session.mount do?" -> Session.mount not in top 5 -> model correctly refused.
  A retrieval failure, not a generation failure. Hypotheses to test in Step 5:
  (a) class name is missing from the embedded method text, (b) keyword search would catch "mount".
- Model mislabels methods (Session.resolve_redirects instead of SessionRedirectMixin.resolve_redirects).

# Baseline (vector search only, all-MiniLM-L6-v2, code text only, top 5)

Answerable questions: 57   (66 total, 9 unanswerable excluded)
Hit rate@5:  0.74
Recall@5:    0.67
MRR@10:      0.54
By kind (hits): lookup 19/27, behaviour 15/20, multi 8/10

# Step 4: why questions missed

- 13 of 15 misses have an expected chunk longer than 256 tokens (model reading limit), vs 22 of 42 hits.
  Suggestive, small sample. Truncation is a risk factor, not the only cause.
- Two misses are short chunks (Session.mount 110 tokens, RequestException 42 tokens): truncation does not explain them.

# Step 4: refusal and answer quality

- Unanswerable: 9/9 refused. Retrieved-chunk questions: 11/12 answered (row 18 refused).
- Row 18 (default hook events): answer is in module-level HOOKS constant, which no chunk contains (Step 1 edge case 3).
- Row 32: valid citation, misleading answer. Retrieval missed resolve_redirects, so the model described rewind_body instead of "body is dropped unless 307/308". A citation checker cannot catch this.
- Metric limits: "refused" matches the phrase anywhere (row 14 was a partial answer); row 8's label omits the Session header chunk that does contain the answer.

# Step 5: Ablation table (57 answerable questions, top 5)

| Version                                   | Hit@5 | Recall@5 | MRR@10 |
|-------------------------------------------|-------|----------|--------|
| Baseline: vector only, code only          | 0.74  | 0.67     | 0.54   |
| + file and symbol name in embedded text   | 0.75  | 0.69     | 0.60   |

5.1: fixed rows 3 (Session.mount) and 13 (RequestException); newly missed row 5.
Rows 8, 9, 31, 48 ranked worse. One question = 1.75 points of hit rate, so +0.01 is a single question.

| + hybrid search (BM25 + vector, RRF)      | 0.79  | 0.71     | 0.62   |

Keyword only (BM25): 0.72 / 0.65 / 0.57.
5.2: fixed rows 32, 5, 14, 7; broke rows 1, 13. Net +2 questions (43 -> 45 of 57).
Of 12 remaining misses, 7 are at rank 6 to 9 (reranker candidates); 5 are far (long chunks?).

| + reranker (ms-marco MiniLM), top 10      | 0.86  | 0.76     | 0.77   |

Reranker depth: 10 -> 0.86/0.76/0.77, 20 -> 0.86/0.79/0.74, 40 -> 0.84/0.77/0.74.
Chose depth 10 (same hit rate as 20, higher MRR, half the cost). Depth was chosen on the same 57 questions.
5.3: fixed rows 57, 1, 20, 28, 48, 9; broke rows 32, 46. Net +4 questions (45 -> 49 of 57).
Still missed (8): rows 32, 36, 46 (rank 8-10); rows 2, 13, 31, 8, 40 (rank 14-40, outside the reranker's pool).

| + pieces for long chunks (vector only)    | 0.81  | 0.74     | 0.63   |
| + pieces + hybrid                         | 0.84  | 0.76     | 0.66   |
| + pieces + hybrid + rerank top 10         | 0.86  | 0.77     | 0.76   |

5.4: pieces help the search stages (+3 questions each) but the final pipeline is unchanged
(49 of 57; the same 8 questions missed). Far misses became near misses (rank 6-16).
Untested idea: the reranker also truncates long chunks (max_length 512); try reranking best pieces.
Decision on keeping pieces: ____ because ____

| 5.5 control: core chunks only (new chunker)  | 0.88 | 0.79 | 0.77 |
| + docstring chunks                            | 0.86 | 0.77 | 0.74 |
| + constants chunks                            | 0.84 | 0.76 | 0.74 |
| + both                                        | 0.84 | 0.76 | 0.71 |

Control is 1 question above the 5.4 result (docs/ chunk removed, chunk order changed; cause not isolated).
Probe ranks: docstrings P2=1. Constants: P1=22 (fails), P3=5, P4=1.
Newly missed vs control: row 2 (docstring, constants, both); row 48 (constants, both).
Decision: docstring chunks in search index; constants kept out of ranking, tried as context expansion (5.5c).

5.5c (constants as context after ranking; docstring chunks in index):
Row 18 / P1 fixed: refusal -> correct answer ("response", hooks.py:22). P3 answered from models.py:95-105.
P4 not a clean test (Session.__init__ comment already says 30). 4 probes only.
Limitation: expansion adds unrelated constants (compat.py:110-115 in 3 of 4 prompts); tighten later.
Search ranking = "+ docstring" row (0.86 / 0.77 / 0.74); answer quality on 57 questions not re-measured.

5.6a: pipeline in scripts/rag.py (pieces + hybrid + rerank 10 + constants as context).
Sample of 20 (every 3rd row; only 1 unanswerable): expected chunk in top 5 for 15 of 19 answerable.
Answered without the expected chunk: rows 13, 31, 46 (to check by hand). Refused honestly: row 40.
~2,500 tokens per question.

5.6b judge (gpt-5-mini, same model as generator), 18 judged answers from a sample of 20:
Expected chunk found (15): faithful 15/15, correct yes 13 / partly 2.
Expected chunk not found (3): faithful 3/3, correct yes 1 / partly 1 / no 1 (row 31).
Faithfulness was at ceiling, so it did not discriminate; correctness did.
Rows 34, 49 "partly" despite chunk found: reference answer may be broader than the question (to check).
Limits: tiny sample, same-model judge, reference answers only verified for sessions.py.

# Retrieval ablation (57 answerable questions, top 5)

| Version                                          | Hit@5 | Recall@5 | MRR@10 |
|--------------------------------------------------|-------|----------|--------|
| Baseline: vector search, code only               | 0.74  | 0.67     | 0.54   |
| + file and symbol name in embedded text (5.1)    | 0.75  | 0.69     | 0.60   |
| + hybrid search, BM25 + vector with RRF (5.2)    | 0.79  | 0.71     | 0.62   |
| + cross-encoder reranker, top 10 (5.3)           | 0.86  | 0.76     | 0.77   |
| + pieces for long chunks (5.4)                   | 0.86  | 0.77     | 0.76   |
| New chunker, docs/ skipped, core chunks (5.5)    | 0.88  | 0.79     | 0.77   |
| + docstring chunks (final index)                 | 0.86  | 0.77     | 0.74   |

Final pipeline = pieces + hybrid + rerank 10 + docstring chunks, with constants added as context after ranking.
One question = 1.75 points of hit rate. Rows 5.5 onward are not strictly comparable to earlier rows
(the chunk set changed), and the depth/pieces choices were made on the same 57 questions.

6.2: Postgres 17 + pgvector 0.8.7 in Docker (pgvector/pgvector:pg17), Python connects via psycopg.
Gotcha 1: "@" in the password broke the DATABASE_URL (use letters and numbers only).
Gotcha 2: a Postgres service already installed on the laptop (postgres.exe) held port 5432, so the app was
talking to the wrong database. Docker's database now uses host port 5433. Found with netstat + tasklist.

# Database pipeline (6.5c), 57 answerable questions, top 5
Hybrid ts_rank: 0.93 / 0.84 / 0.73 (53 of 57). + reranker top 10: 0.89 / 0.81 / 0.74. Step 5 in-memory: 0.86 / 0.77 / 0.74.
Keyword only: ts_rank 0.86, idf 0.70 (my idf ignored term frequency, so ties). max_df 0.5: hit down 2, MRR up 0.02 (noise).
Reranker helped in Step 5 (+4), hurts hit here (-2); first stage is better now.
Caveat: variants chosen on the same 57 questions; gaps are 2 to 4 questions.
Misses: rows 1, 2, 36 at rank 6; row 46 at rank 10.
Decision: service uses hybrid ts_rank, no reranker (revisit with a bigger question set).

6.5d: /ask on the database works for Session.mount (rank 1, correct, cited, via=search/context).
Limitation: constants-as-context still adds an unrelated chunk (models.py REDIRECT_STATI, triggered by
DEFAULT_REDIRECT_LIMIT in Session.__init__). Idea (untested): only add a constant when the question shares a word with it.

6.6 streaming (SSE): /ask/stream sends sources, token, done, error events. One run each, redirects question:
sources 0.8 s, first words 10.5 s, finished 16.3 s (584 pieces); non-streaming /ask 25.6 s (different generation, not a fair comparison).
Retrieval is under a second; the wait is the reasoning model. Idea for Step 8: concise-answer instruction, measured with the eval set.

# Step 8.0d: Step 7.4 refresh checks by hand (2026-11-30)

Repo: AA7696/AI-Powered-Investor-Inteligence-Platform (22 .py files, 7 empty __init__.py), user test@example.com,
real database, API + worker running, scripts/step8_refresh_check.py. All four matched the prediction.

| Step | Change pushed | Commit | Job | Summary | Chunks / files |
|---|---|---|---|---|---|
| 1 add | none | abf6747 | 11, 8 s | indexed 54 chunks | 54 / 15 |
| 2 one line | ask.py line 21 inside main (15-23), no lines added | 733048a | 12, 4 s | unchanged 53, moved 0, added 1, removed 1 | 54 / 15 |
| 3 delete file | extract.py (docstring + main = 2 chunks) | ca40256 | 13, 4 s | unchanged 52, moved 0, added 0, removed 2 | 52 / 14 |
| 4 no change | none | ca40256 | 14, 4 s | unchanged 52, moved 0, added 0, removed 0 | 52 / 14 |

Step 2: only ask.py main got a new row (id 769, has the new line, 1 piece); docstring and QUESTIONS kept ids 721, 722.
Step 3: no extract.py chunks left, 0 orphan pieces in the whole database (ON DELETE CASCADE works).
Not covered: a change that adds lines (expected "moved" for the functions below it in the same file).

# Step 8.0e: memory of the API and worker (Windows, 2026-11-30)

Both warm: the worker had run jobs 11-14, the API had answered /ask. Read by PID (Get-Process), uv launcher rows excluded (~1 MB each).

| Process | Working set now | Peak working set | Private commit |
|---|---|---|---|
| API (uvicorn app.main:app) | 121 MB | 579 MB | 1,869 MB |
| Worker (app.worker) | 33 MB | 697 MB | 2,038 MB |

Peak working set is the number to size by: about 1.3 GB for both, before Postgres, Redis, Next.js and Caddy.
"Now" is low because Windows trims idle processes. Private commit is reserved address space, mostly PyTorch (not all used).
Caveat: Windows with the default PyTorch build; Linux containers with CPU-only PyTorch may differ. Re-measure in 8.5e.

# Step 8.0f: hand check of the HTTPDigestAuth redirect claim (2026-11-30)

Claim (row 43, "How does HTTPDigestAuth respond to a 401?"): "On redirects, the redirect hook resets the
num_401_calls counter. [2]". Chunk [2] = HTTPDigestAuth.handle_redirect, auth.py:268-271.
Verdict: TRUE, and the citation is the right chunk.
- auth.py:268-271: handle_redirect sets self._thread_local.num_401_calls = 1 when r.is_redirect.
- auth.py:339-340: __call__ registers handle_401 and then handle_redirect as response hooks.
Nuances the answer leaves out: the reset is to 1 (not 0), and the counter is per thread (_thread_local).
Also, handle_401 runs first and already resets the counter to 1 for any non-4xx response (auth.py:282-284),
so on a 3xx the redirect hook sets a value that is already 1. The claim is still accurate.

# Step 8.1e: open check (2026-11-30)

Committed as f24573c before its browser check ran against the restarted API (my mistake: the
check and the commit were one command). The API was restarted afterwards and serves the 8.1a
fields. Delete, add and refresh in the dashboard are NOT yet used in the browser (repo 4 unchanged,
newest job 14). To check in 8.1g: delete and re-add AA7696/AI-Powered-Investor-Inteligence-Platform
(new repo id, a new "indexed 52 chunks" job), refresh it (new "unchanged 52" job), add a duplicate.

# Step 8.2d: answer cache latency (2026-12-01)

scripts/step8_cache_latency.py: first 5 answerable golden questions on psf/requests (commit 3c7baaa),
/ask through the real API in-process (TestClient as test@example.com, rate limit lifted for the run),
each asked twice. 5 model calls (~12,500 tokens). Same model as the service (OPENAI_MODEL).

| Run | Median | p95 (slowest of 5) |
|---|---|---|
| Uncached (model answers) | 9.156 s | 11.481 s |
| Cached (Redis answers) | 0.016 s | 0.025 s |

Ablation row "+ Redis cache": retrieval metrics unchanged (the cache sits after retrieval);
latency of a repeated question drops from ~9 s to ~0.02 s. Only repeats benefit: a new question,
or the same question after a new commit, pays the full ~9 s. Small sample (5); in-process, so
no network or Next.js proxy time is included.

# Step 8.5d/e: whole system in Docker (2026-12-01)

Checked as a separate compose project (qacheck: base file only, ports 8010/3010, own empty database):
db and redis healthy -> migrate exited 0 -> api healthy and worker -> web. Through the web container:
wrong invite code refused, sign-up and cookie session work, POST /repos for psf/requests was indexed
by the containerised worker in ~14 s: "indexed 320 chunks" at commit 3c7baaa (same as the local index,
so the CPU-only image chunks the same). Not checked: an answered question (skipped to save tokens).
`docker compose -f docker-compose.yml config`: no ports for db or redis; api and web on 127.0.0.1 only.

Memory in containers (docker stats, after indexing, no question answered, Docker VM 7.5 GiB):
api 368 MiB, worker 579 MiB, db 63 MiB, web 41 MiB, redis 7 MiB; about 1.06 GB in total.
Lower than the Windows peaks in 8.0e (api 579 MB, worker 697 MB). Indexing a much bigger repo, or
answering, may raise the worker and api; size the server with headroom (decided in 8.7).

# Step 8.7: deployed (2026-12-01)

https://codebase-qa.in on AWS EC2 (c7i-flex.large, 2 vCPU, 4 GB, Ubuntu 26.04.1, region ap-southeast-2,
30 GB gp3, Elastic IP 3.105.4.49); Lightsail was not covered by the account's Free-plan credits.
Security group: 22 from the owner's IPv4 only, 80 and 443 from anywhere. ufw: 22/80/443. 2 GB swap.
DNS at GoDaddy: A @ -> 3.105.4.49, CNAME www -> codebase-qa.in.
Docker 29.1.3, Compose 2.40.3; all containers up; migrate exited 0.
Checked from outside: HTTPS with Let's Encrypt certificates for codebase-qa.in and www (until 2027-03-01),
http -> https (308), www -> apex (301, path kept), HSTS/nosniff/Referrer-Policy headers, pages 200,
unknown 404, /docs not exposed, ports 3000/8000/5432/6379 closed, wrong invite code 403, foreign Origin 403.
Owner reports: demo account created, a question answered with citations on the live site.
Not done: backups (owner chose to skip for now); server-side check of that answer's log line.
Cost: c7i-flex.large is $0.11072/h (~$80/month) plus disk and IPv4, against $100 of credits: stop the
instance when not presenting.

# After Step 8: email-code sign-up and continuous deployment (2026-12-02)

Sign-up is open, with the email verified by a 6-digit code (docs/otp_signup_plan.md); password reset
works the same way; the invite code is gone. Email through Resend from codebase-qa.in (region Tokyo);
SPF/DKIM DNS records at GoDaddy checked live with nslookup. Locally, through the real Next.js routes
and API with the email sender writing to a file: sign-up, wrong code, resend cooldown, token reuse,
existing email, unknown email, reset (new password works, old refused), foreign Origin 403.
Live checks from outside: /, /signup, /forgot-password 200; foreign Origin on sign-up 403.
Open: a real sign-up and password reset with a real inbox on the live site.

Continuous deployment by GitHub webhook (docs/cd_plan.md, deploy/README.md section 10). GitHub's
ping to /webhooks/deploy succeeded (owner report); an unsigned POST gets 401 (checked from outside).
This entry is the first commit meant to deploy itself.

Continuous deployment verified (2026-12-02): f363991 reached the server by webhook the minute its CI
finished (13:16 UTC) and was held by the .env check, wrongly, because .env.example marked the
local-only DATABASE_URL as required. The fix, 2a80d30, deployed itself the minute its CI finished
(13:23 UTC): ~/deploy-status "deployed 2a80d30", server checkout at 2a80d30, pages 200 from outside
afterwards. Not yet exercised on the server: a rollback, a backup before a migration, a failure email.

# More languages (C2, docs/languages_plan.md), 2026-12-02

tree-sitter chunkers for JavaScript, TypeScript, Go and Java (functions, class headers, methods as
Class.method, doc comments attached, other top-level code in chunks of up to 60 lines); README and
Markdown docs chunked by heading. Python keeps its ast chunker: psf/requests still gives the same
320 code chunks (+4 README sections). Checked by hand: express 101 chunks (examples skipped),
spf13/cobra 316, google/gson 1,290; nothing skipped as unreadable.
Retrieval, no model calls (scripts/eval_ci.py):
- requests, 57 questions: 0.930 / 0.839 / 0.726 without Markdown; README competing for the top 5
  0.895 / 0.804 (2 questions lost); capped at one place 0.895 / 0.804; out of the top 5 but still
  in the fusion 0.912 / 0.822; code ranked on its own with strong docs as context 0.930 / 0.839 / 0.724 (built).
- express, 22 questions: 0.818 / 0.795 / 0.716 with examples; 0.909 / 0.886 / 0.765 with examples
  skipped (built, all repositories). Questions written after seeing the chunks: likely optimistic.
Not measured: answer quality with docs as context (needs model calls); Go and Java with a question set.
