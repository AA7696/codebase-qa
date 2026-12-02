import type { Metadata } from "next";

import { AuthForm } from "@/components/auth-form";
import { AuthPage } from "@/components/auth-page";

export const metadata: Metadata = { title: "Log in · Codebase Q&A" };

export default function LoginPage() {
  return (
    <AuthPage title="Log in" intro="Pick up where you left off with your repositories.">
      <AuthForm />
    </AuthPage>
  );
}
