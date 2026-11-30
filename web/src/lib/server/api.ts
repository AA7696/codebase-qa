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

export function jsonError(status: number, error: string, headers?: HeadersInit): Response {
  return Response.json({ error }, { status, headers });
}

/**
 * The visitor's IP, to pass to the API for its per-IP login limit. The last entry of
 * X-Forwarded-For is the one added by the closest proxy (Caddy in production), so it is the
 * hardest to fake. With no proxy in front (local development), Next.js fills the header with
 * the connecting address only if the browser did not send one itself.
 */
export function visitorIp(request: NextRequest): string | null {
  const chain = request.headers.get("x-forwarded-for");
  const last = chain?.split(",").pop()?.trim();
  return last || null;
}

export function forwardedFor(request: NextRequest): Record<string, string> {
  const ip = visitorIp(request);
  return ip ? { "X-Forwarded-For": ip } : {};
}

/** The API's 429 ("Too many attempts. Try again in N seconds."), passed on with Retry-After. */
export async function tooManyRequests(response: Response): Promise<Response> {
  const data = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  const message = typeof data?.detail === "string" ? data.detail : "Too many attempts. Try again in a minute.";
  const retryAfter = response.headers.get("retry-after");
  return jsonError(429, message, retryAfter ? { "Retry-After": retryAfter } : undefined);
}

export type LoginResult = { token: string } | { wrong: true } | { limited: Response };

/** Log in against the API. Throws only if the API cannot be reached or answers unexpectedly. */
export async function apiLogin(email: string, password: string, request: NextRequest): Promise<LoginResult> {
  const response = await fetch(`${API_URL}/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded", ...forwardedFor(request) },
    body: new URLSearchParams({ username: email, password }),
    cache: "no-store",
  });
  if (response.status === 401) return { wrong: true };
  if (response.status === 429) return { limited: await tooManyRequests(response) };
  if (!response.ok) throw new Error(`login failed with ${response.status}`);
  const data = (await response.json()) as { access_token: string };
  return { token: data.access_token };
}
