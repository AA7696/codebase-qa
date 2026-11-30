import Link from "next/link";

import { ThemeToggle } from "@/components/theme-toggle";

export function SiteHeader() {
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-4 py-4">
      <Link href="/" className="font-semibold tracking-tight focus-visible:outline-2 focus-visible:outline-link">
        Codebase Q&amp;A
      </Link>
      <nav className="flex items-center gap-1 sm:gap-2" aria-label="Account">
        <Link
          href="/login"
          className="rounded-md px-3 py-1.5 text-sm hover:bg-rule/40 focus-visible:outline-2 focus-visible:outline-link"
        >
          Log in
        </Link>
        <Link
          href="/signup"
          className="rounded-md bg-ink px-3 py-1.5 text-sm font-medium text-paper hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-link"
        >
          Sign up
        </Link>
        <ThemeToggle />
      </nav>
    </header>
  );
}
