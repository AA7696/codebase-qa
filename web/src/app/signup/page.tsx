import type { Metadata } from "next";

import { AuthPage } from "@/components/auth-page";

export const metadata: Metadata = { title: "Sign up · Codebase Q&A" };

export default function SignupPage() {
  return <AuthPage mode="signup" title="Create an account" />;
}
