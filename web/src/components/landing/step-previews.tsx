/**
 * Tiny static drawings of each step, built from the same tokens as the real UI.
 * Decorative: the step text says the same thing, so screen readers skip them.
 * Figures are real: psf/requests indexes to 320 chunks (repo 2 in the database).
 */

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <div
      aria-hidden
      className="flex h-28 flex-col justify-center gap-2 rounded-md border border-rule bg-paper p-3 text-xs"
    >
      {children}
    </div>
  );
}

export function ConnectPreview() {
  return (
    <Frame>
      <span className="font-medium">Repository URL</span>
      <div className="flex gap-2">
        <span className="flex h-8 min-w-0 flex-1 items-center truncate rounded border border-edge px-2 font-mono">
          https://github.com/psf/requests
        </span>
        <span className="flex h-8 shrink-0 items-center rounded bg-ink px-2 font-medium text-paper">
          Add repository
        </span>
      </div>
    </Frame>
  );
}

export function IndexPreview() {
  return (
    <Frame>
      <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
        <span className="truncate font-mono">psf/requests</span>
        <span className="flex shrink-0 items-center gap-1.5 rounded-full border border-edge px-2 py-0.5">
          <span className="size-1.5 rounded-full bg-ink" />
          done
        </span>
      </div>
      <span className="font-mono">indexed 320 chunks</span>
    </Frame>
  );
}

export function CheckPreview() {
  return (
    <Frame>
      <span>
        …returns True when the response status_code is less than 400{" "}
        <span className="rounded border border-edge px-1 font-mono">models.py:861-874</span>
      </span>
      <div className="rounded border border-rule font-mono leading-5">
        <div className="bg-marker/60">
          <span className="inline-block w-9 pr-2 text-right opacity-60">861</span>@property
        </div>
        <div className="bg-marker/60">
          <span className="inline-block w-9 pr-2 text-right opacity-60">862</span>def ok(self) -&gt; bool:
        </div>
      </div>
    </Frame>
  );
}
