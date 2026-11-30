/**
 * Server-side helpers for talking to the FastAPI backend. Only route handlers and
 * server components import this; the browser never sees API_URL or the token.
 */

import type { NextRequest } from "next/server";

/** Where the API lives. Local default; Docker sets API_URL=http://api:8000. */
export const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");

/** The httpOnly cookie that holds the API's login token. */
export const SESSION_COOKIE = "session";

/** Matches the API's token lifetime (TOKEN_MINUTES = 60 in app/security.py). */
const SESSION_SECONDS = 60 * 60;

export const sessionCookieOptions = {
  httpOnly: true,
  sameSite: "lax" as const,
  secure: process.env.NODE_ENV === "production",
  path: "/",
  maxAge: SESSION_SECONDS,
};

export const UNREACHABLE = "Can't reach the server. Try again in a moment.";

/**
 * Blocks cross-site requests on top of SameSite: a state-changing request must come
 * from a page on this same host. Browsers always send Origin on POST and DELETE.
 */
export function sameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  if (!origin || !host) return false;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

export function jsonError(status: number, error: string): Response {
  return Response.json({ error }, { status });
}

/** Log in against the API. Returns the token, null for wrong credentials, or throws if unreachable. */
export async function apiLogin(email: string, password: string): Promise<string | null> {
  const response = await fetch(`${API_URL}/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ username: email, password }),
    cache: "no-store",
  });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`login failed with ${response.status}`);
  const data = (await response.json()) as { access_token: string };
  return data.access_token;
}
