import type { Metadata } from "next";

import { AuthPage } from "@/components/auth-page";
import { EmailCodeForm } from "@/components/email-code-form";

export const metadata: Metadata = { title: "Reset password · Codebase Q&A" };

export default function ForgotPasswordPage() {
  return (
    <AuthPage title="Reset your password" intro="We will email a 6-digit code to the address on your account.">
      <EmailCodeForm flow="password" />
    </AuthPage>
  );
}
