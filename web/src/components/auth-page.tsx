import { Suspense } from "react";

import { SiteHeader } from "@/components/site-header";

/** The frame of the login, sign-up and forgot-password pages. */
export function AuthPage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main id="main" tabIndex={-1} className="mx-auto flex w-full max-w-6xl flex-1 px-4 pb-20 pt-10 focus:outline-none sm:pt-16">
        <div className="flex w-full max-w-sm flex-col gap-6">
          <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
          {/* The login form reads ?reason= from the URL, which happens at request time. */}
          <Suspense fallback={null}>{children}</Suspense>
        </div>
      </main>
    </>
  );
}
