import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import {
  API_URL,
  apiLogin,
  jsonError,
  sameOrigin,
  SESSION_COOKIE,
  sessionCookieOptions,
  UNREACHABLE,
} from "@/lib/server/api";

// The same rules as SignupRequest in app/main.py, so most mistakes get a clear message here.
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** Create the account, then log in, so the person lands in the app straight away. */
export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return jsonError(403, "Request blocked.");

  const body = (await request.json().catch(() => null)) as { email?: unknown; password?: unknown } | null;
  const email = typeof body?.email === "string" ? body.email.trim() : "";
  const password = typeof body?.password === "string" ? body.password : "";
  if (!EMAIL.test(email) || email.length > 255) return jsonError(400, "Enter a valid email address.");
  if (password.length < 8) return jsonError(400, "Use at least 8 characters for the password.");
  if (password.length > 128) return jsonError(400, "Use at most 128 characters for the password.");

  let token: string | null;
  try {
    const response = await fetch(`${API_URL}/signup`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
      cache: "no-store",
    });
    if (response.status === 409) return jsonError(409, "An account with this email already exists. Log in instead.");
    if (response.status === 422) return jsonError(400, "Check the email and password and try again.");
    if (!response.ok) return jsonError(502, UNREACHABLE);
    token = await apiLogin(email, password);
  } catch {
    return jsonError(502, UNREACHABLE);
  }
  if (token === null) return jsonError(502, UNREACHABLE); // just created, so this should not happen

  (await cookies()).set(SESSION_COOKIE, token, sessionCookieOptions);
  return Response.json({ ok: true }, { status: 201 });
}
