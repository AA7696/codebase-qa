import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { HeroDemo } from "@/components/landing/hero-demo";
import { CheckPreview, ConnectPreview, IndexPreview } from "@/components/landing/step-previews";
import { SiteHeader } from "@/components/site-header";
import { results } from "@/content/results";

const steps = [
  {
    title: "Connect a repository",
    body: "Paste the URL of a public GitHub repository.",
    Preview: ConnectPreview,
  },
  {
    title: "It gets indexed",
    body: "The code is split into functions and classes, so a search can find them by meaning and by exact name. A refresh embeds again only the code that changed.",
    Preview: IndexPreview,
  },
  {
    title: "Ask and check",
    body: "Every claim cites a file and line range that opens on GitHub. When the code does not contain the answer, it says so instead of guessing.",
    Preview: CheckPreview,
  },
];

const limits = [
  "Python, JavaScript, TypeScript, Go and Java code (plus README and Markdown docs), from public GitHub repositories, at most 5 repositories each.",
  "Each question is answered on its own, with no memory of earlier ones, and chat history is not saved.",
];

const focusRing = "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-link";

/** A full-width section with a divider above it, a small label and a heading. */
function Section({
  id,
  label,
  title,
  intro,
  children,
}: {
  id: string;
  label: string;
  title: string;
  intro?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="border-t border-rule">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-10 px-4 py-20 sm:px-8 sm:py-24">
        <div className="flex flex-col gap-3">
          <p className="text-xs font-medium uppercase tracking-[0.14em] text-accent">{label}</p>
          <h2 id={id} className="text-3xl font-semibold tracking-tight sm:text-4xl">
            {title}
          </h2>
          {intro && <p className="max-w-[65ch] leading-7 text-muted">{intro}</p>}
        </div>
        {children}
      </div>
    </section>
  );
}

export default function Home() {
  const { hitRate } = results;
  return (
    <div className="flex flex-1 flex-col">
      <SiteHeader />
      <main id="main" tabIndex={-1} className="flex flex-1 flex-col focus:outline-none">
        <section className="mx-auto grid w-full max-w-6xl items-start gap-12 px-4 py-16 sm:px-8 sm:py-20 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          {/* Aligned to the top: centered against the tall demo card, it sat far down on shorter screens. */}
          <div className="flex flex-col gap-6 lg:pt-10">
            <p className="text-xs font-medium uppercase tracking-[0.14em] text-accent">Developer tool</p>
            {/* On wide screens each sentence keeps to one line, as in the design reference. */}
            <h1 className="text-5xl font-bold leading-[1.05] tracking-tight sm:text-6xl lg:text-[3.6rem]">
              <span className="lg:block lg:whitespace-nowrap">Ask a codebase.</span>{" "}
              <span className="lg:block lg:whitespace-nowrap">Check every line.</span>
            </h1>
            <p className="max-w-[44ch] text-lg leading-8 text-muted">
              Index a public GitHub repository, ask questions in plain English, and get answers that cite the exact
              file and lines they come from.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <Link
                href="/signup"
                className={`inline-flex h-11 items-center rounded-md bg-ink px-5 font-medium text-paper hover:opacity-90 ${focusRing}`}
              >
                Sign up
              </Link>
              <Link
                href="/login"
                className={`inline-flex h-11 items-center rounded-md border border-edge px-5 font-medium hover:bg-rule/60 ${focusRing}`}
              >
                Log in
              </Link>
            </div>
          </div>
          <div className="min-w-0">
            <HeroDemo />
          </div>
        </section>

        <Section id="how" label="How it works" title="Three steps, zero config.">
          <ol className="grid gap-8 md:grid-cols-3">
            {steps.map(({ title, body, Preview }, i) => (
              <li key={title} className="flex min-w-0 flex-col gap-2">
                <Preview />
                <span className="mt-4 font-mono text-sm text-muted">{String(i + 1).padStart(2, "0")}</span>
                <h3 className="text-lg font-semibold">{title}</h3>
                <p className="max-w-[42ch] leading-7 text-muted">{body}</p>
              </li>
            ))}
          </ol>
        </Section>

        <Section
          id="measured"
          label="Benchmarks"
          title="Measured, not promised."
          intro={
            <>
              On {results.answerable} answerable and {results.unanswerable} unanswerable questions about the{" "}
              <span className="font-semibold text-ink">{results.repo}</span> library.
            </>
          }
        >
          <dl className="grid gap-6 md:grid-cols-2">
            <div className="flex flex-col gap-3 rounded-xl border border-rule bg-surface p-6 sm:p-8">
              <dt className="text-sm text-muted">Right code in the top 5 results</dt>
              <dd className="flex items-center gap-3 text-5xl font-semibold tracking-tight text-accent sm:text-6xl">
                {hitRate.before.toFixed(2)}
                <ArrowRight className="size-9 shrink-0 sm:size-11" aria-hidden />
                <span className="sr-only">to</span>
                {hitRate.after.toFixed(2)}
              </dd>
              <dd className="max-w-[48ch] leading-7 text-muted">
                The share of questions where the code holding the answer was among the 5 chunks retrieved: from{" "}
                {hitRate.beforeLabel} to {hitRate.afterLabel}.
              </dd>
            </div>
            <div className="flex flex-col gap-3 rounded-xl border border-rule bg-surface p-6 sm:p-8">
              <dt className="text-sm text-muted">Refused when the code has no answer</dt>
              <dd className="text-5xl font-semibold tracking-tight text-accent sm:text-6xl">
                {results.refused} of {results.unanswerable}
              </dd>
              <dd className="max-w-[48ch] leading-7 text-muted">
                Questions the repository cannot answer got &ldquo;I don&rsquo;t know&rdquo; instead of a guess.
              </dd>
            </div>
          </dl>
          <p className="-mt-4 max-w-[65ch] text-sm leading-6 text-muted">{results.caveat}</p>
        </Section>

        <Section id="limits" label="Limits" title="What it can't do (yet).">
          <ul className="flex max-w-[65ch] flex-col gap-4 leading-7">
            {limits.map((limit) => (
              <li key={limit} className="flex gap-3">
                <span aria-hidden className="mt-2.5 size-1.5 shrink-0 rounded-full bg-accent" />
                <span className="text-muted">{limit}</span>
              </li>
            ))}
          </ul>
        </Section>
      </main>

      <footer className="border-t border-rule">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-10 sm:px-8">
          <span className="font-semibold tracking-tight">Codebase Q&amp;A</span>
          <span className="text-sm text-muted">Ask questions, check every line.</span>
        </div>
      </footer>
    </div>
  );
}
