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
  "Python code only, from public GitHub repositories, at most 5 repositories each.",
  "Each question is answered on its own, with no memory of earlier ones, and chat history is not saved.",
  "A login lasts one hour, and there is no refresh yet.",
];

export default function Home() {
  const { hitRate } = results;
  return (
    // The grid covers the whole page; the part below the hero has a solid background, so the
    // grid shows only behind the header and the hero, while <main> still starts at the hero.
    <div className="bg-grid flex flex-1 flex-col">
      <SiteHeader />
      <main id="main" tabIndex={-1} className="flex flex-1 flex-col focus:outline-none">
        <section className="mx-auto grid w-full max-w-6xl items-start gap-10 px-4 pb-16 pt-8 sm:pt-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
          <div className="flex flex-col gap-5 lg:pt-6">
            <h1 className="text-4xl font-bold leading-tight tracking-tight sm:text-5xl">
              Ask a codebase. Check every line.
            </h1>
            <p className="max-w-[48ch] text-lg leading-8">
              Index a public GitHub repository, ask questions in plain English, and get answers that cite the exact
              file and lines they come from.
            </p>
            <div className="flex flex-wrap gap-3">
              <Link
                href="/signup"
                className="inline-flex h-10 items-center rounded-md bg-ink px-4 font-medium text-paper hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-link"
              >
                Sign up
              </Link>
              <Link
                href="/login"
                className="inline-flex h-10 items-center rounded-md border border-edge px-4 font-medium hover:bg-rule/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-link"
              >
                Log in
              </Link>
            </div>
          </div>
          <div className="min-w-0 rounded-lg bg-paper">
            <HeroDemo />
          </div>
        </section>

        <div className="flex-1 border-t border-rule bg-paper">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-20 px-4 py-20">

        <section aria-labelledby="how" className="flex flex-col gap-6">
          <h2 id="how" className="text-2xl font-semibold">
            How it works
          </h2>
          <ol className="grid gap-6 sm:grid-cols-3">
            {steps.map(({ title, body, Preview }, i) => (
              <li key={title} className="flex min-w-0 flex-col gap-2">
                <Preview />
                <span className="mt-2 font-mono text-sm">{i + 1}</span>
                <h3 className="font-semibold">{title}</h3>
                <p className="max-w-[40ch] leading-7">{body}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="measured" className="flex flex-col gap-6">
          <div className="flex flex-col gap-2">
            <h2 id="measured" className="text-2xl font-semibold">
              Measured, not promised
            </h2>
            <p className="max-w-[65ch] leading-7">
              On {results.answerable} answerable and {results.unanswerable} unanswerable questions about the{" "}
              <span className="font-mono text-[0.95em]">{results.repo}</span> library.
            </p>
          </div>
          <dl className="grid gap-6 sm:grid-cols-2">
            <div className="flex flex-col gap-2 border-t border-rule pt-4">
              <dt className="font-semibold">Right code in the top 5 results</dt>
              <dd className="font-mono text-3xl">
                {hitRate.before.toFixed(2)} → {hitRate.after.toFixed(2)}
              </dd>
              <dd className="max-w-[40ch] leading-7">
                The share of questions where the code holding the answer was among the 5 chunks retrieved: from{" "}
                {hitRate.beforeLabel} to {hitRate.afterLabel}.
              </dd>
            </div>
            <div className="flex flex-col gap-2 border-t border-rule pt-4">
              <dt className="font-semibold">Refused when the code has no answer</dt>
              <dd className="font-mono text-3xl">
                {results.refused} of {results.unanswerable}
              </dd>
              <dd className="max-w-[40ch] leading-7">
                Questions the repository cannot answer got &ldquo;I don&rsquo;t know&rdquo; instead of a guess.
              </dd>
            </div>
          </dl>
          <p className="max-w-[65ch] text-sm leading-6">{results.caveat}</p>
        </section>

        <section aria-labelledby="limits" className="flex flex-col gap-4">
          <h2 id="limits" className="text-2xl font-semibold">
            Limits
          </h2>
          <ul className="flex max-w-[65ch] list-disc flex-col gap-2 pl-5 leading-7">
            {limits.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </section>
        </div>
        </div>
      </main>
    </div>
  );
}
