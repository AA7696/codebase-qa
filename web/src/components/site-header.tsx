import Link from "next/link";

import { ThemeToggle } from "@/components/theme-toggle";

export function SiteHeader() {
  return (
    // Stays at the top while scrolling; the page shows faintly through it.
    <header className="sticky top-0 z-40 border-b border-rule bg-paper/85 backdrop-blur-md">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-4 py-4 sm:px-8">
        <Link href="/" className="font-semibold tracking-tight">
          Codebase Q&amp;A
        </Link>
        <nav className="flex items-center gap-1 sm:gap-2" aria-label="Account">
          <Link href="/login" className="rounded-md px-3 py-1.5 text-sm text-muted hover:text-ink">
            Log in
          </Link>
          <Link
            href="/signup"
            className="rounded-md bg-ink px-4 py-2 text-sm font-medium text-paper hover:opacity-90 focus-visible:outline-offset-2"
          >
            Sign up
          </Link>
          <ThemeToggle />
        </nav>
      </div>
    </header>
  );
}
