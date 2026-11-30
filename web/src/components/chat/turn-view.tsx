"use client";

import { Copy, RotateCcw } from "lucide-react";
import { toast } from "sonner";

import { AnswerText } from "@/components/chat/answer-text";
import { SourcesList } from "@/components/chat/sources-list";
import type { Turn } from "@/components/chat/types";
import { Button } from "@/components/ui/button";
import type { Repo } from "@/lib/client/api";

type Props = {
  turn: Turn;
  repo: Repo;
  activeSource: number | null;
  onActivate: (n: number | null) => void;
  onRetry: () => void;
};

function seconds(turn: Turn): string {
  return turn.finishedAt ? `${((turn.finishedAt - turn.startedAt) / 1000).toFixed(1)} s` : "";
}

/** One question and its answer, in whichever of the doc's stages it is in. */
export function TurnView({ turn, repo, activeSource, onActivate, onRetry }: Props) {
  const { status, sources } = turn;

  async function copy() {
    try {
      await navigator.clipboard.writeText(turn.text);
      toast("Answer copied");
    } catch {
      toast.error("Could not copy. Select the text and copy it instead.");
    }
  }

  return (
    <article className="flex flex-col gap-3" aria-busy={status === "searching" || status === "reading" || status === "streaming"}>
      <p className="self-start rounded-lg border border-rule px-3 py-2 font-medium">{turn.question}</p>

      {/* Stage lines are announced politely to screen readers as they change. */}
      <div aria-live="polite" className="text-sm">
        {status === "searching" && <p>Searching the code…</p>}
        {status === "reading" && (
          <p>
            Found {sources.length} {sources.length === 1 ? "place" : "places"} in the code. Reading them…
          </p>
        )}
      </div>

      {status === "refused" ? (
        <p className="max-w-[72ch] rounded-md border border-edge px-3 py-2 leading-7">
          The retrieved code did not contain an answer. Try naming the file, class or function you mean.
        </p>
      ) : (
        turn.text && (
          <AnswerText text={turn.text} sources={sources} activeSource={activeSource} onActivate={onActivate} />
        )
      )}

      {status === "failed" && (
        <div role="alert" className="flex flex-wrap items-center gap-3">
          <p className="text-sm font-medium">{turn.error}</p>
          <Button variant="secondary" size="sm" onClick={onRetry}>
            <RotateCcw className="size-4" aria-hidden /> Retry
          </Button>
        </div>
      )}

      {status === "stopped" && (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm">Stopped.</p>
          <Button variant="secondary" size="sm" onClick={onRetry}>
            <RotateCcw className="size-4" aria-hidden /> Ask again
          </Button>
        </div>
      )}

      {status === "done" && (
        <div className="flex items-center gap-3 text-xs">
          <Button variant="ghost" size="sm" onClick={() => void copy()}>
            <Copy className="size-4" aria-hidden /> Copy
          </Button>
          <span>Answered in {seconds(turn)}</span>
        </div>
      )}

      {/* On narrow screens the sources sit under each answer; wide screens use the side column. */}
      {sources.length > 0 && status !== "searching" && (
        <details className="lg:hidden" open={status === "done" || status === "refused"}>
          <summary className="cursor-pointer text-sm font-medium">Sources ({sources.length})</summary>
          <div className="mt-2">
            <SourcesList repo={repo} sources={sources} activeSource={activeSource} onActivate={onActivate} />
          </div>
        </details>
      )}
    </article>
  );
}
