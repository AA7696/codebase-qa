import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import { API_URL, jsonError, sameOrigin, SESSION_COOKIE, UNREACHABLE } from "@/lib/server/api";

/**
 * Forwards the browser's requests to the API with the token from the httpOnly cookie.
 * Only these paths and methods get through; sign-up, login, the API docs and the
 * webhook are not reachable here. The response body is passed straight through, so
 * server-sent events from /ask/stream stream to the browser as they arrive.
 */
const ALLOWED: { pattern: RegExp; methods: string[] }[] = [
  { pattern: /^me$/, methods: ["GET"] },
  { pattern: /^repos$/, methods: ["GET", "POST"] },
  { pattern: /^repos\/\d+$/, methods: ["DELETE"] },
  { pattern: /^repos\/\d+\/refresh$/, methods: ["POST"] },
  { pattern: /^jobs$/, methods: ["GET"] },
  { pattern: /^jobs\/\d+$/, methods: ["GET"] },
  { pattern: /^ask$/, methods: ["POST"] },
  { pattern: /^ask\/stream$/, methods: ["POST"] },
];

async function forward(request: NextRequest, ctx: RouteContext<"/api/proxy/[...path]">) {
  const path = (await ctx.params).path.join("/");
  const rule = ALLOWED.find((r) => r.pattern.test(path));
  if (!rule) return jsonError(404, "Not found.");
  if (!rule.methods.includes(request.method)) return jsonError(405, "Method not allowed.");
  if (request.method !== "GET" && !sameOrigin(request)) return jsonError(403, "Request blocked.");

  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE)?.value;
  if (!token) return jsonError(401, "Your session has ended. Log in again.");

  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  const contentType = request.headers.get("content-type");
  if (contentType) headers["Content-Type"] = contentType;

  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}/${path}${request.nextUrl.search}`, {
      method: request.method,
      headers,
      body: request.method === "GET" ? undefined : await request.text(),
      cache: "no-store",
      signal: request.signal, // the browser stopping a stream also stops the API call
    });
  } catch {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    return jsonError(502, UNREACHABLE);
  }

  if (upstream.status === 401) {
    // The token expired or is no longer valid: forget it, so the next page sends the person to log in.
    cookieStore.delete(SESSION_COOKIE);
    return jsonError(401, "Your session has ended. Log in again.");
  }

  const responseHeaders = new Headers();
  for (const name of ["content-type", "retry-after"]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  responseHeaders.set("Cache-Control", "no-store");
  responseHeaders.set("X-Accel-Buffering", "no");
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export const GET = forward;
export const POST = forward;
export const DELETE = forward;
