import { SiteHeader } from "@/components/site-header";

/** Shared layout for the not-found and error pages: what happened, and where to go next. */
export function MessagePage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <main id="main" tabIndex={-1} className="mx-auto flex w-full max-w-6xl flex-1 px-4 pb-20 pt-10 focus:outline-none sm:pt-16">
        <div className="flex max-w-[60ch] flex-col gap-4">
          <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
          {children}
        </div>
      </main>
    </>
  );
}

export const primaryLink =
  "inline-flex h-10 items-center rounded-md bg-ink px-4 font-medium text-paper hover:opacity-90";
export const textLink = "inline-flex h-10 items-center px-2 text-link underline underline-offset-2";
