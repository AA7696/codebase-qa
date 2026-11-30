"use client";

import { ExternalLink } from "lucide-react";

import type { Source } from "@/components/chat/types";
import { cn } from "@/lib/cn";
import type { Repo } from "@/lib/client/api";

/** https://github.com/owner/name/blob/<commit>/<file>#L<start>-L<end>, as the design doc specifies. */
export function githubUrl(repo: Repo, s: Source): string | null {
  if (!repo.url) return null;
  return `${repo.url}/blob/${repo.commit_sha ?? "HEAD"}/${s.file}#L${s.start}-L${s.end}`;
}

type Props = {
  repo: Repo;
  sources: Source[];
  activeSource: number | null;
  onActivate: (n: number | null) => void;
};

export function SourcesList({ repo, sources, activeSource, onActivate }: Props) {
  return (
    <ol className="flex flex-col border-t border-rule">
      {sources.map((s, i) => {
        const n = i + 1;
        const url = githubUrl(repo, s);
        return (
          <li
            key={n}
            onMouseEnter={() => onActivate(n)}
            className={cn(
              "flex gap-3 border-b border-rule px-2 py-2.5 transition-colors duration-200 motion-reduce:transition-none",
              activeSource === n && "bg-marker/60",
            )}
          >
            <span className="w-5 shrink-0 text-right font-mono text-xs leading-5">{n}</span>
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="truncate font-mono text-xs leading-5" title={s.file}>
                {s.file}
              </span>
              <span className="flex flex-wrap items-center gap-x-2 text-xs">
                <span className="font-mono">
                  {s.start}-{s.end}
                </span>
                <span className="truncate">{s.name}</span>
                {s.via === "context" && (
                  <span className="rounded border border-edge px-1" title="Added because the retrieved code mentions it, not found by the search">
                    added context
                  </span>
                )}
              </span>
            </div>
            {url && (
              <a
                href={url}
                target="_blank"
                rel="noreferrer"
                aria-label={`Open ${s.file} lines ${s.start} to ${s.end} on GitHub`}
                className="shrink-0 self-center rounded p-1 text-link hover:bg-rule/40 focus-visible:outline-2 focus-visible:outline-link"
              >
                <ExternalLink className="size-4" aria-hidden />
              </a>
            )}
          </li>
        );
      })}
    </ol>
  );
}
