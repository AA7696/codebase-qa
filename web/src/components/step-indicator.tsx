import { Check } from "lucide-react";

import { cn } from "@/lib/cn";

const STEPS = ["Email", "Code", "Password"] as const;

/** Where the person is in the three steps of sign-up or password reset. */
export function StepIndicator({ current }: { current: 1 | 2 | 3 }) {
  return (
    <ol className="flex items-center gap-2" aria-label="Progress">
      {STEPS.map((name, i) => {
        const n = i + 1;
        const done = n < current;
        const now = n === current;
        return (
          <li key={name} aria-current={now ? "step" : undefined} className={cn("flex items-center gap-2", n < STEPS.length && "flex-1")}>
            <span
              className={cn(
                "flex size-7 shrink-0 items-center justify-center rounded-full border text-sm font-semibold",
                done && "border-ink bg-ink text-paper",
                now && "border-ink border-2",
                !done && !now && "border-edge text-ink/70",
              )}
            >
              {done ? <Check className="size-4" aria-hidden /> : n}
            </span>
            <span className={cn("text-sm", now ? "font-semibold" : "text-ink/70")}>
              {name}
              {done && <span className="sr-only"> (done)</span>}
            </span>
            {n < STEPS.length && <span aria-hidden className={cn("h-px min-w-3 flex-1", done ? "bg-ink" : "bg-rule")} />}
          </li>
        );
      })}
    </ol>
  );
}
