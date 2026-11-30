import { cn } from "@/lib/cn";
import type { JobStatus } from "@/lib/client/api";

export type BadgeKind = JobStatus | "ready" | "updating";

const labels: Record<BadgeKind, string> = {
  queued: "Waiting",
  running: "Indexing",
  done: "Done",
  failed: "Failed",
  ready: "Ready",
  updating: "Updating",
};

/** A small pill. Busy states have a hollow dot, finished ones a filled dot; failed is bold. */
export function StatusBadge({ kind }: { kind: BadgeKind }) {
  const busy = kind === "queued" || kind === "running" || kind === "updating";
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 rounded-full border border-edge px-2 py-0.5 text-xs",
        kind === "failed" && "font-semibold",
      )}
    >
      <span className={cn("size-1.5 rounded-full", busy ? "border border-ink" : "bg-ink")} aria-hidden />
      {labels[kind]}
    </span>
  );
}
