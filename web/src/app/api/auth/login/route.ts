import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import {
  apiLogin,
  jsonError,
  type LoginResult,
  sameOrigin,
  setSessionCookies,
  UNREACHABLE,
} from "@/lib/server/api";

export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return jsonError(403, "Request blocked.");

  const body = (await request.json().catch(() => null)) as { email?: unknown; password?: unknown } | null;
  const email = typeof body?.email === "string" ? body.email.trim() : "";
  const password = typeof body?.password === "string" ? body.password : "";
  if (!email || !password) return jsonError(400, "Enter your email and password.");

  let result: LoginResult;
  try {
    result = await apiLogin(email, password, request);
  } catch {
    return jsonError(502, UNREACHABLE);
  }
  if ("limited" in result) return result.limited;
  if ("wrong" in result) return jsonError(401, "Incorrect email or password.");

  setSessionCookies(await cookies(), result.tokens);
  return Response.json({ ok: true });
}
