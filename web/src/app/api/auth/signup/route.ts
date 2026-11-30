import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import {
  API_URL,
  apiLogin,
  forwardedFor,
  jsonError,
  type LoginResult,
  sameOrigin,
  SESSION_COOKIE,
  sessionCookieOptions,
  tooManyRequests,
  UNREACHABLE,
} from "@/lib/server/api";

// The same rules as SignupRequest in app/main.py, so most mistakes get a clear message here.
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** Create the account, then log in, so the person lands in the app straight away. */
export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return jsonError(403, "Request blocked.");

  const body = (await request.json().catch(() => null)) as {
    email?: unknown;
    password?: unknown;
    invite_code?: unknown;
  } | null;
  const email = typeof body?.email === "string" ? body.email.trim() : "";
  const password = typeof body?.password === "string" ? body.password : "";
  if (!EMAIL.test(email) || email.length > 255) return jsonError(400, "Enter a valid email address.");
  if (password.length < 8) return jsonError(400, "Use at least 8 characters for the password.");
  if (password.length > 128) return jsonError(400, "Use at most 128 characters for the password.");
  const inviteCode = typeof body?.invite_code === "string" ? body.invite_code.trim() : "";
  if (!inviteCode) return jsonError(400, "Enter your invite code.");

  let result: LoginResult;
  try {
    const response = await fetch(`${API_URL}/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...forwardedFor(request) },
      body: JSON.stringify({ email, password, invite_code: inviteCode }),
      cache: "no-store",
    });
    if (response.status === 403) {
      // "That invite code is not valid." or "Sign-up is closed."
      const data = (await response.json().catch(() => null)) as { detail?: unknown } | null;
      return jsonError(403, typeof data?.detail === "string" ? data.detail : "Sign-up is closed.");
    }
    if (response.status === 409) return jsonError(409, "An account with this email already exists. Log in instead.");
    if (response.status === 422) return jsonError(400, "Check the email and password and try again.");
    if (response.status === 429) return tooManyRequests(response);
    if (!response.ok) return jsonError(502, UNREACHABLE);
    result = await apiLogin(email, password, request);
  } catch {
    return jsonError(502, UNREACHABLE);
  }
  if ("limited" in result) {
    // The account exists, but this login was over the limit: say so instead of a generic error.
    return jsonError(429, "Your account was created. Log in in a minute (too many attempts just now).");
  }
  if ("wrong" in result) return jsonError(502, UNREACHABLE); // just created, so this should not happen

  (await cookies()).set(SESSION_COOKIE, result.token, sessionCookieOptions);
  return Response.json({ ok: true }, { status: 201 });
}
