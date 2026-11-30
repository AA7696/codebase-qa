import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import { apiLogin, jsonError, sameOrigin, SESSION_COOKIE, sessionCookieOptions, UNREACHABLE } from "@/lib/server/api";

export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return jsonError(403, "Request blocked.");

  const body = (await request.json().catch(() => null)) as { email?: unknown; password?: unknown } | null;
  const email = typeof body?.email === "string" ? body.email.trim() : "";
  const password = typeof body?.password === "string" ? body.password : "";
  if (!email || !password) return jsonError(400, "Enter your email and password.");

  let token: string | null;
  try {
    token = await apiLogin(email, password);
  } catch {
    return jsonError(502, UNREACHABLE);
  }
  if (token === null) return jsonError(401, "Incorrect email or password.");

  (await cookies()).set(SESSION_COOKIE, token, sessionCookieOptions);
  return Response.json({ ok: true });
}
