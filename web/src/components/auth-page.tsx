import Link from "next/link";
import { Suspense } from "react";

import { AuthPreview } from "@/components/auth-preview";
import { ThemeToggle } from "@/components/theme-toggle";

/**
 * The frame of the login, sign-up and forgot-password pages: the form centered in the left
 * half, and on wide screens a real answer with its cited code on the right.
 */
export function AuthPage({ title, intro, children }: { title: string; intro: string; children: React.ReactNode }) {
  return (
    <div className="grid flex-1 lg:min-h-dvh lg:grid-cols-2">
      <div className="flex min-w-0 flex-col px-4 sm:px-8">
        <header className="flex items-center justify-between gap-4 py-4">
          <Link href="/" className="font-semibold tracking-tight">
            Codebase Q&amp;A
          </Link>
          <ThemeToggle />
        </header>
        <main
          id="main"
          tabIndex={-1}
          className="flex flex-1 items-center justify-center pb-16 pt-8 focus:outline-none sm:pt-12"
        >
          <div className="flex w-full max-w-sm flex-col gap-8">
            <div className="flex flex-col gap-2">
              <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{title}</h1>
              <p className="leading-7">{intro}</p>
            </div>
            {/* The login form reads ?reason= from the URL, which happens at request time. */}
            <Suspense fallback={null}>{children}</Suspense>
          </div>
        </main>
      </div>
      <AuthPreview />
    </div>
  );
}
