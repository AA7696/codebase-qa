import type { Metadata } from "next";

import { AuthPage } from "@/components/auth-page";
import { EmailCodeForm } from "@/components/email-code-form";

export const metadata: Metadata = { title: "Sign up · Codebase Q&A" };

export default function SignupPage() {
  return (
    <AuthPage title="Create an account">
      <EmailCodeForm flow="signup" />
    </AuthPage>
  );
}
