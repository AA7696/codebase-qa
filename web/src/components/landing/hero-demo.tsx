"use client";

import { useState } from "react";

import { hero } from "@/content/hero";
import { cn } from "@/lib/cn";

type Part = { kind: "text"; text: string } | { kind: "cite"; n: number };

/** Split the answer into text and [n] citation markers. */
function parts(answer: string): Part[] {
  return answer
    .split(/(\[\d+\])/)
    .filter(Boolean)
    .map((piece) => {
      const m = piece.match(/^\[(\d+)\]$/);
      return m ? { kind: "cite", n: Number(m[1]) } : { kind: "text", text: piece };
    });
}

const fileName = hero.file.split("/").pop();

/**
 * A question, the recorded answer, and the code it cites. Hovering, focusing or tapping a
 * citation chip highlights the cited lines. That highlight is the page's only decorative motion.
 */
export function HeroDemo() {
  const [active, setActive] = useState<number | null>(null);
  const cited = active !== null ? hero.citations[active] : null;
  const githubUrl = `https://github.com/${hero.repo}/blob/${hero.commit}/${hero.file}#L${hero.citations[1].start}-L${hero.citations[1].end}`;

  return (
    <figure className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-rule bg-surface">
      <div className="flex flex-col gap-3 p-4 sm:p-5">
        <p className="font-semibold">{hero.question}</p>
        <p className="max-w-[70ch] leading-7">
          {parts(hero.answer).map((p, i) => {
            if (p.kind === "text") return <span key={i}>{p.text}</span>;
            const c = hero.citations[p.n];
            const pressed = active === p.n;
            return (
              <button
                key={i}
                type="button"
                aria-pressed={pressed}
                aria-label={`Citation ${p.n}: ${fileName} lines ${c.start} to ${c.end}. Highlight the lines.`}
                onMouseEnter={() => setActive(p.n)}
                onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(p.n)}
                onBlur={() => setActive(null)}
                onClick={() => setActive(pressed ? null : p.n)}
                className={cn(
                  "mx-0.5 rounded border px-1.5 py-0.5 align-baseline font-mono text-xs",
                  "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-link",
                  pressed ? "border-edge bg-marker/60" : "border-rule hover:border-edge",
                )}
              >
                {fileName}:{c.start}-{c.end}
              </button>
            );
          })}
        </p>
      </div>

      <div className="flex items-center justify-between gap-3 border-t border-rule px-4 py-2 font-mono text-xs sm:px-5">
        <span className="truncate text-muted">
          {hero.repo} · {hero.file}
        </span>
        <a className="shrink-0 font-medium text-link hover:underline underline-offset-2" href={githubUrl} target="_blank" rel="noreferrer">
          On GitHub
        </a>
      </div>

      <pre className="overflow-x-auto border-t border-rule py-2 font-mono text-[13px] leading-6" aria-label={`${hero.file}, lines ${hero.lines[0].n} to ${hero.lines[hero.lines.length - 1].n}`}>
        {hero.lines.map((line) => {
          const on = cited !== null && line.n >= cited.start && line.n <= cited.end;
          return (
            <div
              key={line.n}
              className={cn(
                "pr-4 transition-colors duration-200 motion-reduce:transition-none",
                on ? "bg-marker/60" : "bg-transparent",
              )}
            >
              <span className="inline-block w-12 select-none pr-3 text-right text-muted">{line.n}</span>
              {line.text || " "}
            </div>
          );
        })}
      </pre>

      <figcaption className="border-t border-rule px-4 py-2 text-xs text-muted sm:px-5">
        A real answer from the evaluation run, unedited. The code is requests at commit {hero.commit.slice(0, 7)}.
      </figcaption>
    </figure>
  );
}
