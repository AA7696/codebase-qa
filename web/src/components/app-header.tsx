import Link from "next/link";
import { Suspense } from "react";

import { LogoutButton } from "@/components/logout-button";
import { ThemeToggle } from "@/components/theme-toggle";
import { getCurrentUser } from "@/lib/server/session";

async function SignedInEmail() {
  const user = await getCurrentUser();
  return <span className="hidden truncate text-sm sm:inline">{user.email}</span>;
}

/** Header inside the app. The email streams in; the rest is part of the static shell. */
export function AppHeader() {
  return (
    <header className="border-b border-rule">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-4 py-3">
        <Link href="/dashboard" className="font-semibold tracking-tight focus-visible:outline-2 focus-visible:outline-link">
          Codebase Q&amp;A
        </Link>
        <div className="flex min-w-0 items-center gap-2">
          <Suspense fallback={null}>
            <SignedInEmail />
          </Suspense>
          <LogoutButton />
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
