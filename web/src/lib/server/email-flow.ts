/**
 * Sign-up and password reset by an emailed code: the Next.js side of the API's
 * /signup/{start,verify,complete} and /password/{start,verify,complete}.
 *
 * The short-lived token from "verify" is kept in an httpOnly cookie between steps 2 and 3,
 * so page scripts never see it. "complete" logs the person in with the session cookie.
 */

import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import {
  API_URL,
  forwardedFor,
  jsonError,
  sameOrigin,
  SESSION_COOKIE,
  sessionCookieOptions,
  tooManyRequests,
  UNREACHABLE,
} from "@/lib/server/api";

export type Flow = "signup" | "password";
const STEPS = ["start", "verify", "complete"] as const;
type Step = (typeof STEPS)[number];

// The same rules as the API, so most mistakes get a clear message without a round trip.
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const CODE = /^\d{6}$/;

/** Matches TOKEN_MINUTES = 15 in app/email_codes.py. */
const TOKEN_SECONDS = 15 * 60;

const tokenCookie = (flow: Flow) => `${flow}_token`;
const tokenCookieOptions = {
  httpOnly: true,
  sameSite: "strict" as const,
  secure: process.env.NODE_ENV === "production",
  path: "/api/auth",
  maxAge: TOKEN_SECONDS,
};

const EXPIRED: Record<Flow, string> = {
  signup: "Your email check has expired. Start again.",
  password: "Your reset has expired. Start again.",
};

type Body = { email?: unknown; code?: unknown; password?: unknown } | null;

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

/** Checks the browser's input for one step; returns the JSON to send to the API, or an error. */
async function apiBody(flow: Flow, step: Step, body: Body): Promise<Record<string, string> | Response> {
  if (step === "start" || step === "verify") {
    const email = text(body?.email).trim();
    if (!EMAIL.test(email) || email.length > 255) return jsonError(400, "Enter a valid email address.");
    if (step === "start") return { email };
    const code = text(body?.code).replace(/\s+/g, "");
    if (!CODE.test(code)) return jsonError(400, "Enter the 6-digit code from the email.");
    return { email, code };
  }
  const password = text(body?.password);
  if (password.length < 8) return jsonError(400, "Use at least 8 characters for the password.");
  if (password.length > 128) return jsonError(400, "Use at most 128 characters for the password.");
  const token = (await cookies()).get(tokenCookie(flow))?.value;
  if (!token) return jsonError(400, EXPIRED[flow]);
  return { token, password };
}

export function isStep(step: string): step is Step {
  return (STEPS as readonly string[]).includes(step);
}

export async function emailFlowStep(request: NextRequest, flow: Flow, step: Step): Promise<Response> {
  if (!sameOrigin(request)) return jsonError(403, "Request blocked.");

  const body = (await request.json().catch(() => null)) as Body;
  const sent = await apiBody(flow, step, body);
  if (sent instanceof Response) return sent;

  let response: Response;
  try {
    response = await fetch(`${API_URL}/${flow}/${step}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...forwardedFor(request) },
      body: JSON.stringify(sent),
      cache: "no-store",
    });
  } catch {
    return jsonError(502, UNREACHABLE);
  }

  if (response.status === 429) return tooManyRequests(response);
  if (response.status === 422) return jsonError(400, "Check what you entered and try again.");
  if ([400, 403, 404, 409, 503].includes(response.status)) {
    // The API's messages are written for people ("No account with this email.", ...).
    const data = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    return jsonError(response.status, typeof data?.detail === "string" ? data.detail : UNREACHABLE);
  }
  if (!response.ok) return jsonError(502, UNREACHABLE);

  const data = (await response.json().catch(() => null)) as {
    message?: unknown;
    token?: unknown;
    access_token?: unknown;
  } | null;
  const jar = await cookies();
  if (step === "start") {
    return Response.json({ message: text(data?.message) });
  }
  if (step === "verify") {
    if (typeof data?.token !== "string") return jsonError(502, UNREACHABLE);
    jar.set(tokenCookie(flow), data.token, tokenCookieOptions);
    return Response.json({ ok: true });
  }
  if (typeof data?.access_token !== "string") return jsonError(502, UNREACHABLE);
  jar.delete({ name: tokenCookie(flow), path: tokenCookieOptions.path });
  jar.set(SESSION_COOKIE, data.access_token, sessionCookieOptions);
  return Response.json({ ok: true });
}
