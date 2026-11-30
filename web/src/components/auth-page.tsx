import { Suspense } from "react";

import { AuthForm } from "@/components/auth-form";
import { SiteHeader } from "@/components/site-header";

export function AuthPage({ mode, title }: { mode: "login" | "signup"; title: string }) {
  return (
    <>
      <SiteHeader />
      <main id="main" tabIndex={-1} className="mx-auto flex w-full max-w-6xl flex-1 px-4 pb-20 pt-10 focus:outline-none sm:pt-16">
        <div className="flex w-full max-w-sm flex-col gap-6">
          <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
          {/* The form reads ?reason= from the URL, which happens at request time. */}
          <Suspense fallback={null}>
            <AuthForm mode={mode} />
          </Suspense>
        </div>
      </main>
    </>
  );
}
