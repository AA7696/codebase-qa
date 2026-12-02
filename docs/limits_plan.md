# Plan: removing the three limits on the landing page

Status: order approved (A, C1, B, C2, C3) on 2026-12-02. **A is built** (sessions of 7 days,
renewed on use; no "log out everywhere" button, by the owner's choice). Items marked **Proposal**
are my suggestions; the open questions are at the end.

The landing page lists:

1. Python code only, from public GitHub repositories, at most 5 repositories each.
2. Each question is answered on its own, with no memory of earlier ones, and chat history is not saved.
3. A login lasts one hour, and there is no refresh yet.

Every push to `master` now deploys itself, so each part below ships as its own small, tested
step, and the landing page's list is updated as each limit goes away.

## Part A: stay logged in (limit 3), smallest, do first

Today: one JWT valid for 60 minutes in an httpOnly cookie; when it expires the person is sent to
log in again. Tokens cannot be revoked.

**Proposal:**
- **Two tokens.** A short access token (15 minutes) and a **refresh token** valid for **7 days**
  (owner's choice), renewed on every use, in its own httpOnly cookie. (Built with path `/`, not
  `/api/auth`, because the dashboard pages renew the session too, in `web/src/proxy.ts`.)
- **Sessions table** (`sessions`: user, hash of the refresh token, created, last used, expires,
  revoked, user agent). Only a hash is stored, like the email codes.
- **Rotation with reuse detection.** Each refresh issues a new refresh token and retires the old
  one; if a retired token is ever used again (a sign it was stolen), every session of that user
  is revoked.
- **Silent renewal.** The Next.js proxy and the server-side session check renew the access token
  when it has expired, so the person never sees it happen.
- **Bonus fixes:** log out ends the session on the server too; a **password reset logs out every
  other session** (closes the gap noted in the OTP plan). No "Log out everywhere" button (owner's choice).
- **Access ends at once** on logout or reset: each access token names its session, and every request
  checks that the session is still active. A 60-second grace period lets two tabs renew at the same time.
- Tests: renewal, expiry after 30 days, rotation, reuse detection, logout, reset revokes sessions.

Size: small to medium (one table, a few endpoints, Next.js proxy changes). No new costs.

## Part B: conversations with memory (limit 2), biggest change for users

Today: `/ask` answers one question; nothing is stored. The answer cache is keyed on the question.

**Proposal:**
- **Tables:** `conversations` (user, repo, title, created, updated) and `messages` (conversation,
  role, text, sources, refused, tokens, created). Each user sees only their own (same isolation
  rules and tests as repos).
- **Follow-up questions.** "What about its timeout?" is rewritten by the model into a standalone
  question using the last few turns, *then* searched, so retrieval stays as good as today. The
  answer prompt also gets a short summary of the last turns. The rewrite costs a small model call,
  counted in the daily token budget.
- **Cache:** only standalone questions use the answer cache (a follow-up's meaning depends on the
  conversation); the rewritten question can be cached.
- **UI:** a conversation list per repository (new, continue, rename, delete), the chat keeps its
  history on reload, and each answer keeps its citations.
- **Retention:** kept until the person deletes the conversation or the repository (deleting a
  repository deletes its conversations).
- **Evaluation:** a small set of follow-up questions about requests, scored like the current
  evaluation, so we can measure that follow-ups retrieve the right code.

Size: the largest of the three for the UI; medium for the backend. Costs: one extra small model
call per follow-up.

## Part C: more than Python, private repositories, more than 5 (limit 1)

Three separate things; each can be done or skipped on its own.

### C1. More repositories per user (easy)

The 5 is a cost and disk choice, not a technical one. **Proposal:** make it a setting
(`MAX_REPOS_PER_USER`, default **10**), keep the per-repository size limits (100 MB, 3,000
chunks), and add a **global disk guard**: indexing refuses new repositories when the database
passes a size you choose. Measured today: psf/requests is 320 chunks; the 30 GB server disk has
room, the 2 vCPU server is the slower part (embedding is CPU-bound).

### C2. More languages (medium)

Today the chunker uses Python's own `ast`, the keyword search splits Python identifiers, and
answers pull in module constants by reading Python assignments.

**Proposal:**
- **tree-sitter** (one library with grammars for many languages) to split code into functions,
  classes and methods, the same idea as the Python chunker. First languages:
  **JavaScript/TypeScript, Go, Java** (the most common on GitHub after Python).
- Other text files that matter for questions (README, Markdown docs) chunked by heading.
- Python keeps its current chunker, so its measured quality does not change; the CI evaluation
  stays on requests, and a **second evaluation set** on one JavaScript/TypeScript repository
  (about 20 questions) measures the new languages before they are announced.
- The Docker image grows by the grammars (tens of MB).

### C3. Private repositories (largest, riskiest)

**Proposal:** a **GitHub App** with read-only access to repository contents. The person installs
it on the repositories they choose; the server gets a short-lived token per clone (no long-lived
GitHub passwords or personal tokens stored). Webhooks for refresh come through the same app.

What it needs: a GitHub App registration (you), its private key on the server (`.env`), an
"Install on GitHub" step in the dashboard, and handling for uninstalls and lost access.

Things to weigh:
- **Privacy:** code from private repositories is sent to OpenAI to answer questions. The site
  would need to say so clearly before connecting a repository (and a privacy page).
- **Security:** a leak would expose other people's private code; this raises the bar for
  everything else (backups, server access, logging).
- **Cost:** private repositories are often larger.

## Suggested order

1. **A** stay logged in (small, also fixes the password-reset gap)
2. **C1** more repositories per user (a setting and a disk guard)
3. **B** conversations with memory
4. **C2** more languages
5. **C3** private repositories, only if you want it after weighing privacy and security

Each step: plan details confirmed with you, built with tests, reviewed locally, then pushed
(which deploys it), and the landing page's limits list updated.

## Open questions

1. Which parts do you want, and in this order?
2. How long should "stay logged in" last (30 days proposed)?
3. Repository limit per user (10 proposed), and a total disk limit for the database?
4. Which languages first (JavaScript/TypeScript, Go, Java proposed)?
5. Private repositories: yes (with a GitHub App and a privacy notice), later, or no?
