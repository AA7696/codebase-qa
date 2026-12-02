# Plan: open sign-up with email verification by one-time code (OTP)

Status: draft for review, questions answered (2026-12-02). Nothing in it has been built yet.

Decided with the owner (2026-12-02): emails sent with **Resend** from `codebase-qa.in`;
**open sign-up** (the invite code is removed; the read-only demo account stays); the email is
**verified first**, and the account is created only after the code is confirmed; **no extra
protections** (no global token cap, no CAPTCHA, no smaller limits for new users).

Items marked **Proposal** are my suggestions, listed again under "Questions" at the end.

## The flow

1. **Email.** The visitor enters an email. The API creates a 6-digit code, stores only its hash
   with a 10-minute expiry, and emails the code.
2. **Code.** The visitor enters the code. The API checks it (at most 5 wrong tries per code) and
   returns a short-lived **sign-up token** (15 minutes) that proves this email was verified.
3. **Password.** The visitor chooses a password. The API creates the account with that verified
   email and logs them in, straight to the dashboard (as now).

No unverified accounts ever exist. Existing accounts (yours, the demo account) are unaffected.

## Rules

| Rule | Value |
|---|---|
| Code | 6 digits from `secrets` (cryptographically random), stored as an HMAC-SHA256 hash, never in plain text |
| Expiry | 10 minutes; a new code replaces the old one |
| Wrong tries | 5 per code, then the code is void and a new one must be requested |
| Resend | at most once every 60 seconds per email, and 5 codes per email per day |
| Per-IP limit | 10 per minute per IP for the sign-up and reset steps together, separate from login's 5 (owner's choice after O2, 2026-12-02: one typo plus a new code used up the shared 5) |
| Sign-up token | JWT signed with `JWT_SECRET`, purpose "signup", the email, 15 minutes, single use |
| Email already registered | Step 1 says so on the form: "An account with this email already exists. Log in instead." (owner's choice; it does let anyone check whether an email is registered) |

## Forgot password (same machinery)

1. On the login page, "Forgot password?" asks for the email; the API emails a 6-digit code
   (same rules: 10 minutes, 5 tries, resend cooldown, daily cap). An email with no account gets
   "No account with this email." on the form, consistent with the sign-up choice above.
2. The code returns a short-lived reset token (15 minutes, single use, purpose "reset").
3. The new password replaces the old one and the person is logged in.

Limit: login tokens issued before the reset stay valid until they expire (at most 1 hour), since
tokens are not revoked (see "What's not there" in the auth overview).

## Changes

| Part | What changes |
|---|---|
| Database | New table `email_codes` (email, purpose signup or reset, code hash, expires_at, tries, sent_count, last_sent_at), one Alembic migration |
| API | `POST /signup/start`, `/signup/verify`, `/signup/complete` and `POST /password/start`, `/password/verify`, `/password/complete`; the old `POST /signup` and the invite code are removed |
| Email | `app/email.py`, the one module that talks to Resend over HTTPS (with `httpx`); plain-text and simple HTML message. Subject without the code ("Your Codebase Q&A verification code" / "Reset your Codebase Q&A password"); the body has the code, that it expires in 10 minutes, and "ignore this if it wasn't you" |
| Settings | `RESEND_API_KEY`, `EMAIL_FROM` (for example `Codebase Q&A <no-reply@codebase-qa.in>`); `INVITE_CODE` removed. Without a key, sign-up and password reset are closed (503); there is no development shortcut, local testing also sends real emails |
| Web | The sign-up page becomes three steps (email, code with a "Send a new code" button and countdown, password); a "Forgot password?" page with the same three steps; the Next.js routes for both; landing page and README wording updated |
| Tests | A fake email sender records messages, so tests read the code without sending anything: the happy path, wrong code, expiry, 5 tries, resend cooldown, daily cap, token reuse, already-registered email, Resend being down, and the same for password reset (including that a reset token cannot complete a sign-up and the other way round) |

## Steps (one commit each, as before)

1. **O1 Backend:** table, email module, the sign-up and reset endpoints, tests; the invite code removed.
2. **O2 Web:** the three-step sign-up page, the forgot-password page, and their routes.
3. **O3 Resend setup (you):** a Resend account, add `codebase-qa.in` in Resend, then add the DNS
   records it shows (SPF and DKIM, plus its MX for bounces) at GoDaddy, then create an API key.
4. **O4 Deploy:** the key and `EMAIL_FROM` go into the server's `.env`, pull and rebuild, then
   one real sign-up and one password reset with your own email on https://codebase-qa.in.

## Known risk (accepted)

Without a global token cap or a CAPTCHA, someone with many inboxes (disposable email services)
could create many accounts, each with its own 25,000-token daily budget, paid from your OpenAI
account. Backstops: the OpenAI spending limit, and stopping the instance. Adding a global daily
cap later is a small change.

## Answers to the open questions (2026-12-02)

1. Email already registered: said on the form.
2. No development shortcut: a Resend key is always needed (tests use a fake sender).
3. The code is only in the email body, not the subject.
4. Forgot password by OTP: included now.
