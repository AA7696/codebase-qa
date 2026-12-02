import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import { API_URL, jsonError, REFRESH_COOKIE, sameOrigin, SESSION_COOKIE } from "@/lib/server/api";

/** Ends the session on the server (so its tokens stop working at once) and forgets the cookies. */
export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return jsonError(403, "Request blocked.");
  const jar = await cookies();
  const refreshToken = jar.get(REFRESH_COOKIE)?.value;
  if (refreshToken) {
    try {
      await fetch(`${API_URL}/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
        cache: "no-store",
      });
    } catch {
      // The API is unreachable: the cookies still go, and the session expires on its own.
    }
  }
  jar.delete(SESSION_COOKIE);
  jar.delete(REFRESH_COOKIE);
  return Response.json({ ok: true });
}
