import type { NextRequest } from "next/server";

import { jsonError } from "@/lib/server/api";
import { emailFlowStep, isStep } from "@/lib/server/email-flow";

/** POST /api/auth/signup/start | verify | complete */
export async function POST(request: NextRequest, ctx: RouteContext<"/api/auth/signup/[step]">) {
  const { step } = await ctx.params;
  if (!isStep(step)) return jsonError(404, "Not found.");
  return emailFlowStep(request, "signup", step);
}
