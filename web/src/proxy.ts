/**
 * Silent session renewal (docs/limits_plan.md, part A). Runs before the dashboard pages and the
 * API proxy: when the 15-minute access token is missing or about to expire and a refresh token
 * is there, it swaps the refresh token for new tokens and passes them on both to this request
 * (so the page or proxy uses the new one right away) and to the browser.
 */

import { type NextRequest, NextResponse } from "next/server";

import {
  apiRefresh,
  REFRESH_COOKIE,
  refreshCookieOptions,
  SESSION_COOKIE,
  sessionCookieOptions,
} from "@/lib/server/api";

/** Renew a little before expiry, so a request never reaches the API with a token that just lapsed. */
const RENEW_SECONDS_BEFORE = 60;

function expiresSoon(token: string): boolean {
  try {
    const payload = JSON.parse(Buffer.from(token.split(".")[1], "base64url").toString()) as { exp?: number };
    return typeof payload.exp !== "number" || payload.exp - Date.now() / 1000 < RENEW_SECONDS_BEFORE;
  } catch {
    return true;
  }
}

export async function proxy(request: NextRequest) {
  const access = request.cookies.get(SESSION_COOKIE)?.value;
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (!refresh || (access && !expiresSoon(access))) return NextResponse.next();

  let tokens: Awaited<ReturnType<typeof apiRefresh>>;
  try {
    tokens = await apiRefresh(refresh, request);
  } catch {
    return NextResponse.next(); // the API is unreachable: carry on, the page shows its own error
  }

  if (tokens === "invalid") {
    // The session has ended: forget both cookies, so the page sends the person to log in.
    request.cookies.delete(SESSION_COOKIE);
    request.cookies.delete(REFRESH_COOKIE);
    const response = NextResponse.next({ request: { headers: request.headers } });
    response.cookies.delete(SESSION_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
    return response;
  }

  request.cookies.set(SESSION_COOKIE, tokens.access);
  request.cookies.set(REFRESH_COOKIE, tokens.refresh);
  const response = NextResponse.next({ request: { headers: request.headers } });
  response.cookies.set(SESSION_COOKIE, tokens.access, sessionCookieOptions);
  response.cookies.set(REFRESH_COOKIE, tokens.refresh, refreshCookieOptions);
  return response;
}

export const config = {
  matcher: ["/dashboard/:path*", "/api/proxy/:path*"],
};
