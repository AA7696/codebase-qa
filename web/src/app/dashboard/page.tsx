import type { Metadata } from "next";
import { Suspense } from "react";

import { AppHeader } from "@/components/app-header";
import { Dashboard } from "@/components/dashboard/dashboard";
import { getCurrentUser } from "@/lib/server/session";

export const metadata: Metadata = { title: "Dashboard · Codebase Q&A" };

/** Checks the session on the server before any dashboard data loads. */
async function SignedIn({ children }: { children: React.ReactNode }) {
  await getCurrentUser();
  return <>{children}</>;
}

export default function DashboardPage() {
  return (
    <>
      <AppHeader />
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 focus:outline-none">
        <Suspense fallback={<p className="text-sm">Loading…</p>}>
          <SignedIn>
            <Dashboard />
          </SignedIn>
        </Suspense>
      </main>
    </>
  );
}
