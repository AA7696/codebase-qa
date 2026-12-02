"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/** Why the person was sent to log in (set by the dashboard's session check). */
const reasons: Record<string, string> = {
  required: "Log in to see your dashboard.",
  expired: "Your session has ended. Log in again.",
};

/** The login form. Sign-up and password reset are in email-code-form.tsx. */
export function AuthForm() {
  const router = useRouter();
  const reason = reasons[useSearchParams().get("reason") ?? ""];
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.get("email"), password: form.get("password") }),
      });
      if (response.ok) {
        router.push("/dashboard");
        router.refresh();
        return;
      }
      const data = (await response.json().catch(() => null)) as { error?: string } | null;
      setError(data?.error ?? "Something went wrong. Try again.");
    } catch {
      setError("Can't reach the server. Try again in a moment.");
    }
    setBusy(false);
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      {reason && <p className="rounded-md border border-edge px-3 py-2 text-sm">{reason}</p>}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="email">Email</Label>
        <Input id="email" name="email" type="email" autoComplete="email" required maxLength={255} className="h-11" />
      </div>

      <div className="flex flex-col gap-1.5">
        <div className="flex items-baseline justify-between gap-3">
          <Label htmlFor="password">Password</Label>
          <Link href="/forgot-password" className="text-sm text-link underline underline-offset-2">
            Forgot password?
          </Link>
        </div>
        <div className="flex gap-2">
          <Input
            id="password"
            name="password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            required
            maxLength={128}
            className="h-11"
          />
          <Button
            variant="secondary"
            onClick={() => setShowPassword((s) => !s)}
            aria-pressed={showPassword}
            aria-controls="password"
            className="h-11 w-20 shrink-0"
          >
            {showPassword ? "Hide" : "Show"}
          </Button>
        </div>
      </div>

      {/* role="alert" makes screen readers announce the message when it appears. */}
      <p role="alert" className="min-h-6 text-sm font-medium">
        {error}
      </p>

      <Button type="submit" disabled={busy} className="h-11">
        {busy ? "Logging in…" : "Log in"}
      </Button>

      <p className="text-sm">
        No account yet?{" "}
        <Link href="/signup" className="text-link underline underline-offset-2">
          Sign up
        </Link>
      </p>
    </form>
  );
}
