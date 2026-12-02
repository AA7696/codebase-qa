import type { NextRequest } from "next/server";

import { jsonError } from "@/lib/server/api";
import { emailFlowStep, isStep } from "@/lib/server/email-flow";

/** POST /api/auth/password/start | verify | complete (forgot password) */
export async function POST(request: NextRequest, ctx: RouteContext<"/api/auth/password/[step]">) {
  const { step } = await ctx.params;
  if (!isStep(step)) return jsonError(404, "Not found.");
  return emailFlowStep(request, "password", step);
}
