"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Flow = "signup" | "password";
type Step = "email" | "code" | "password";

/** Matches RESEND_SECONDS = 60 in app/email_codes.py. */
const RESEND_SECONDS = 60;

const copy = {
  signup: {
    stepNames: { email: "Your email", code: "Check your email", password: "Choose a password" },
    finish: "Create account",
    finishing: "Creating account…",
    passwordLabel: "Password",
    footer: { text: "Already have an account?", href: "/login", label: "Log in" },
  },
  password: {
    stepNames: { email: "Your email", code: "Check your email", password: "New password" },
    finish: "Set new password",
    finishing: "Saving…",
    passwordLabel: "New password",
    footer: { text: "Remembered it?", href: "/login", label: "Log in" },
  },
} as const;

const STEP_NUMBER: Record<Step, number> = { email: 1, code: 2, password: 3 };

type Result = { ok: true; data: { message?: string } } | { ok: false; error: string; retryAfter?: number };

async function post(flow: Flow, step: string, body: object): Promise<Result> {
  try {
    const response = await fetch(`/api/auth/${flow}/${step}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = (await response.json().catch(() => null)) as { error?: string; message?: string } | null;
    if (response.ok) return { ok: true, data: data ?? {} };
    const retryAfter = Number(response.headers.get("retry-after")) || undefined;
    return { ok: false, error: data?.error ?? "Something went wrong. Try again.", retryAfter };
  } catch {
    return { ok: false, error: "Can't reach the server. Try again in a moment." };
  }
}

/** The three steps of sign-up or password reset: email, the emailed code, then a password. */
export function EmailCodeForm({ flow }: { flow: Flow }) {
  const router = useRouter();
  const c = copy[flow];
  const [step, setStep] = useState<Step>("email");
  const [email, setEmail] = useState("");
  const [sentMessage, setSentMessage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [resendAt, setResendAt] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const heading = useRef<HTMLHeadingElement>(null);
  const firstStep = useRef(true);

  // The "Send a new code" countdown.
  useEffect(() => {
    if (resendAt <= now) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [resendAt, now]);
  const waitSeconds = Math.max(0, Math.ceil((resendAt - now) / 1000));

  // Move focus to the new step's heading, so keyboard and screen-reader users follow along.
  useEffect(() => {
    if (firstStep.current) {
      firstStep.current = false;
      return;
    }
    heading.current?.focus();
  }, [step]);

  function startCountdown(seconds: number) {
    const t = Date.now();
    setNow(t);
    setResendAt(t + seconds * 1000);
  }

  function goTo(next: Step) {
    setError(null);
    setNotice(null);
    setStep(next);
  }

  async function sendCode(address: string): Promise<boolean> {
    const result = await post(flow, "start", { email: address });
    if (!result.ok) {
      setError(result.error);
      if (result.retryAfter) startCountdown(result.retryAfter);
      return false;
    }
    setSentMessage(result.data.message || `We sent a 6-digit code to ${address}.`);
    startCountdown(RESEND_SECONDS);
    return true;
  }

  async function onEmail(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const address = String(new FormData(event.currentTarget).get("email") ?? "").trim();
    setBusy(true);
    setError(null);
    if (await sendCode(address)) {
      setEmail(address);
      goTo("code");
    }
    setBusy(false);
  }

  async function onResend() {
    setBusy(true);
    setError(null);
    setNotice(null);
    if (await sendCode(email)) setNotice("A new code is on its way. Only the newest code works.");
    setBusy(false);
  }

  async function onCode(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = String(new FormData(event.currentTarget).get("code") ?? "");
    setBusy(true);
    setError(null);
    setNotice(null);
    const result = await post(flow, "verify", { email, code });
    if (result.ok) goTo("password");
    else setError(result.error);
    setBusy(false);
  }

  async function onPassword(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get("password") ?? "");
    setBusy(true);
    setError(null);
    const result = await post(flow, "complete", { password });
    if (result.ok) {
      router.push("/dashboard");
      router.refresh();
      return;
    }
    setError(result.error);
    setBusy(false);
  }

  const alert = (
    // role="alert" makes screen readers announce the message when it appears.
    <p role="alert" className="min-h-6 text-sm font-medium">
      {error}
    </p>
  );

  const startAgain = (
    <button
      type="button"
      onClick={() => goTo("email")}
      className="self-start text-sm text-link underline underline-offset-2"
    >
      {step === "code" ? "Use a different email" : "Start again"}
    </button>
  );

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <p className="text-sm">Step {STEP_NUMBER[step]} of 3</p>
        <h2 ref={heading} tabIndex={-1} className="text-lg font-semibold focus:outline-none">
          {c.stepNames[step]}
        </h2>
      </div>

      {step === "email" && (
        <form onSubmit={onEmail} className="flex flex-col gap-5">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="email">Email</Label>
            <Input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              required
              maxLength={255}
              defaultValue={email}
              aria-describedby="email-hint"
            />
            <p id="email-hint" className="text-sm">
              We&apos;ll email you a 6-digit code.
            </p>
          </div>
          {alert}
          <Button type="submit" disabled={busy}>
            {busy ? "Sending…" : "Send code"}
          </Button>
        </form>
      )}

      {step === "code" && (
        <form onSubmit={onCode} className="flex flex-col gap-5">
          <p className="text-sm">{sentMessage} If it isn&apos;t there, check your spam folder.</p>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="code">6-digit code</Label>
            <Input
              id="code"
              name="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\s*(\d\s*){6}"
              title="The 6 digits from the email"
              required
              maxLength={11}
              className="font-mono text-lg tracking-[0.3em]"
            />
          </div>
          {notice && <p className="text-sm">{notice}</p>}
          {alert}
          <Button type="submit" disabled={busy}>
            {busy ? "Checking…" : "Continue"}
          </Button>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Button variant="secondary" size="sm" onClick={onResend} disabled={busy || waitSeconds > 0}>
              {waitSeconds > 0 ? `Send a new code (${waitSeconds}s)` : "Send a new code"}
            </Button>
            {startAgain}
          </div>
        </form>
      )}

      {step === "password" && (
        <form onSubmit={onPassword} className="flex flex-col gap-5">
          {/* Lets password managers save the new password under this email. */}
          <input type="email" name="username" autoComplete="username" value={email} readOnly hidden />
          <p className="text-sm">
            Email confirmed: <span className="font-medium">{email}</span>
          </p>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="password">{c.passwordLabel}</Label>
            <div className="flex gap-2">
              <Input
                id="password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                required
                minLength={8}
                maxLength={128}
                aria-describedby="password-hint"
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
            <p id="password-hint" className="text-sm">
              At least 8 characters.
            </p>
          </div>
          {alert}
          <Button type="submit" disabled={busy}>
            {busy ? c.finishing : c.finish}
          </Button>
          {startAgain}
        </form>
      )}

      <p className="text-sm">
        {c.footer.text}{" "}
        <Link href={c.footer.href} className="text-link underline underline-offset-2">
          {c.footer.label}
        </Link>
      </p>
    </div>
  );
}
