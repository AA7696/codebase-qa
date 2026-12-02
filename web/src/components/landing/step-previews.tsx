/**
 * Tiny static drawings of each step, built from the same tokens as the real UI.
 * Decorative: the step text says the same thing, so screen readers skip them.
 * Figures are real: psf/requests indexes to 320 chunks (repo 2 in the database).
 */

import { Check } from "lucide-react";

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <div
      aria-hidden
      className="flex h-32 flex-col justify-center gap-2 rounded-xl border border-rule bg-surface p-4 text-xs"
    >
      {children}
    </div>
  );
}

export function ConnectPreview() {
  return (
    <Frame>
            <div className="flex gap-2">
        <span className="flex h-9 min-w-0 flex-1 items-center truncate rounded-md border border-rule px-3 font-mono text-muted">
          https://github.com/psf/requests
        </span>
        <span className="flex h-9 shrink-0 items-center rounded-md bg-ink px-3 font-medium text-paper">
          Add repository
        </span>
      </div>
    </Frame>
  );
}

export function IndexPreview() {
  return (
    <Frame>
      <div className="flex items-center justify-between gap-2 rounded-md border border-rule px-3 py-2">
        <span className="truncate font-mono text-muted">psf/requests</span>
        <span className="flex shrink-0 items-center gap-1 font-medium text-accent">
          <Check className="size-3.5" />
          done
        </span>
      </div>
      <span className="px-1 font-mono text-muted">indexed 320 chunks</span>
    </Frame>
  );
}

export function CheckPreview() {
  return (
    <Frame>
      <span className="text-muted">
        …returns True when the response status_code is less than 400{" "}
        <span className="rounded border border-rule px-1 font-mono text-ink">models.py:861-874</span>
      </span>
      <div className="flex flex-col gap-1 font-mono leading-5">
        <div className="rounded bg-marker/60">
          <span className="inline-block w-9 pr-2 text-right text-muted">861</span>@property
        </div>
        <div className="rounded bg-marker/60">
          <span className="inline-block w-9 pr-2 text-right text-muted">862</span>def ok(self) -&gt; bool:
        </div>
      </div>
    </Frame>
  );
}
