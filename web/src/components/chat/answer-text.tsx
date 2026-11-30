"use client";

import ReactMarkdown, { type Components } from "react-markdown";

import type { Source } from "@/components/chat/types";
import { cn } from "@/lib/cn";

type Props = {
  text: string;
  sources: Source[];
  activeSource: number | null;
  onActivate: (n: number | null) => void;
};

/** Turns "[2]" into a link the renderer below shows as a chip. Unknown numbers stay plain text. */
function linkCitations(text: string, count: number): string {
  return text.replace(/\[(\d+)\]/g, (whole, n: string) => {
    const i = Number(n);
    return i >= 1 && i <= count ? `[${whole}](#cite-${i})` : whole;
  });
}

/**
 * The model's answer as markdown. It was written by a model reading someone else's code, so:
 * raw HTML is skipped, images are dropped (no requests to outside servers), and links the
 * model wrote are shown as plain text. Only citation chips are interactive.
 */
export function AnswerText({ text, sources, activeSource, onActivate }: Props) {
  const components: Components = {
    a({ href, children }) {
      const m = href?.match(/^#cite-(\d+)$/);
      if (!m) return <span>{children}</span>;
      const n = Number(m[1]);
      const s = sources[n - 1];
      const fileName = s.file.split("/").pop();
      const pressed = activeSource === n;
      return (
        <button
          type="button"
          aria-pressed={pressed}
          aria-label={`Source ${n}: ${fileName} lines ${s.start} to ${s.end}. Highlight it in the sources.`}
          title={`${s.file}:${s.start}-${s.end}`}
          onMouseEnter={() => onActivate(n)}
          onFocus={() => onActivate(n)}
          onClick={() => onActivate(pressed ? null : n)}
          className={cn(
            "mx-0.5 rounded border px-1 align-baseline font-mono text-xs",
            "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-link",
            pressed ? "border-edge bg-marker/60" : "border-rule hover:border-edge",
          )}
        >
          {n}
        </button>
      );
    },
    p: ({ children }) => <p className="my-3 first:mt-0 last:mb-0">{children}</p>,
    ul: ({ children }) => <ul className="my-3 list-disc space-y-1.5 pl-5">{children}</ul>,
    ol: ({ children }) => <ol className="my-3 list-decimal space-y-1.5 pl-5">{children}</ol>,
    code: ({ children, className }) => (
      <code className={cn("rounded bg-rule/50 px-1 font-mono text-[0.9em]", className)}>{children}</code>
    ),
    pre: ({ children }) => (
      <pre className="my-3 overflow-x-auto rounded-md border border-rule p-3 font-mono text-sm [&_code]:bg-transparent [&_code]:p-0">
        {children}
      </pre>
    ),
    h1: ({ children }) => <p className="my-3 font-semibold">{children}</p>,
    h2: ({ children }) => <p className="my-3 font-semibold">{children}</p>,
    h3: ({ children }) => <p className="my-3 font-semibold">{children}</p>,
  };

  return (
    <div className="max-w-[72ch] leading-7">
      <ReactMarkdown skipHtml disallowedElements={["img"]} components={components}>
        {linkCitations(text, sources.length)}
      </ReactMarkdown>
    </div>
  );
}
