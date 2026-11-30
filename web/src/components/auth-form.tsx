"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Mode = "login" | "signup";

const copy = {
  login: {
    action: "/api/auth/login",
    submit: "Log in",
    busy: "Logging in…",
    passwordAutocomplete: "current-password",
    switchText: "No account yet?",
    switchLink: { href: "/signup", label: "Sign up" },
  },
  signup: {
    action: "/api/auth/signup",
    submit: "Create account",
    busy: "Creating account…",
    passwordAutocomplete: "new-password",
    switchText: "Already have an account?",
    switchLink: { href: "/login", label: "Log in" },
  },
} as const;

/** Why the person was sent to log in (set by the dashboard's session check). */
const reasons: Record<string, string> = {
  required: "Log in to see your dashboard.",
  expired: "Your session has ended. Log in again.",
};

export function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const reason = reasons[useSearchParams().get("reason") ?? ""];
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const c = copy[mode];

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const response = await fetch(c.action, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: form.get("email"),
          password: form.get("password"),
          ...(mode === "signup" ? { invite_code: form.get("invite_code") } : {}),
        }),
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
    <form onSubmit={onSubmit} className="flex flex-col gap-5">
      {mode === "login" && reason && (
        <p className="rounded-md border border-edge px-3 py-2 text-sm">{reason}</p>
      )}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="email">Email</Label>
        <Input id="email" name="email" type="email" autoComplete="email" required maxLength={255} />
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="password">Password</Label>
        <div className="flex gap-2">
          <Input
            id="password"
            name="password"
            type={showPassword ? "text" : "password"}
            autoComplete={c.passwordAutocomplete}
            required
            minLength={mode === "signup" ? 8 : undefined}
            maxLength={128}
            aria-describedby={mode === "signup" ? "password-hint" : undefined}
          />
          <Button
            variant="secondary"
            onClick={() => setShowPassword((s) => !s)}
            aria-pressed={showPassword}
            aria-controls="password"
            className="w-20 shrink-0"
          >
            {showPassword ? "Hide" : "Show"}
          </Button>
        </div>
        {mode === "signup" && (
          <p id="password-hint" className="text-sm">
            At least 8 characters.
          </p>
        )}
      </div>

      {mode === "signup" && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="invite-code">Invite code</Label>
          <Input
            id="invite-code"
            name="invite_code"
            autoComplete="off"
            required
            maxLength={200}
            aria-describedby="invite-hint"
          />
          <p id="invite-hint" className="text-sm">
            Sign-up is by invitation. Ask the owner for a code.
          </p>
        </div>
      )}

      {/* role="alert" makes screen readers announce the message when it appears. */}
      <p role="alert" className="min-h-6 text-sm font-medium">
        {error}
      </p>

      <Button type="submit" disabled={busy}>
        {busy ? c.busy : c.submit}
      </Button>

      <p className="text-sm">
        {c.switchText}{" "}
        <Link href={c.switchLink.href} className="text-link underline underline-offset-2">
          {c.switchLink.label}
        </Link>
      </p>
    </form>
  );
}
