import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

import { jsonError, sameOrigin, SESSION_COOKIE } from "@/lib/server/api";

export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return jsonError(403, "Request blocked.");
  (await cookies()).delete(SESSION_COOKIE);
  return Response.json({ ok: true });
}
