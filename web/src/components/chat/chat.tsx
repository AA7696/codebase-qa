"use client";

import { ArrowLeft, Square } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import useSWR from "swr";

import { AskError, askStream } from "@/components/chat/ask-stream";
import { SourcesList } from "@/components/chat/sources-list";
import { TurnView } from "@/components/chat/turn-view";
import { isBusy, type Turn } from "@/components/chat/types";
import { Button } from "@/components/ui/button";
import { fetcher, type Repo } from "@/lib/client/api";

const MAX_QUESTION = 1000; // AskRequest in app/main.py

export function Chat({ repoId }: { repoId: number }) {
  const repos = useSWR<Repo[]>("repos", fetcher);
  const repo = repos.data?.find((r) => r.id === repoId);

  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [activeTurn, setActiveTurn] = useState<number | null>(null);
  const [activeSource, setActiveSource] = useState<number | null>(null);
  const abort = useRef<AbortController | null>(null);
  const nextId = useRef(1);
  const lastTurnRef = useRef<HTMLDivElement | null>(null);

  const busy = turns.some(isBusy);
  const shownTurn = turns.find((t) => t.id === activeTurn) ?? null;

  // Stop any running answer when leaving the page.
  useEffect(() => () => abort.current?.abort(), []);

  // Bring a new question into view.
  const turnCount = turns.length;
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    lastTurnRef.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }, [turnCount]);

  function update(id: number, change: (t: Turn) => Partial<Turn>) {
    setTurns((all) => all.map((t) => (t.id === id ? { ...t, ...change(t) } : t)));
  }

  async function ask(text: string) {
    const id = nextId.current++;
    const controller = new AbortController();
    abort.current = controller;
    setTurns((all) => [
      ...all,
      { id, question: text, status: "searching", sources: [], text: "", error: null, startedAt: Date.now(), finishedAt: null },
    ]);
    setActiveTurn(id);
    setActiveSource(null);

    let ended = false;
    try {
      await askStream(
        repoId,
        text,
        (event) => {
          if (event.type === "sources") update(id, () => ({ status: "reading", sources: event.sources }));
          else if (event.type === "token") update(id, (t) => ({ status: "streaming", text: t.text + event.text }));
          else if (event.type === "done") {
            ended = true;
            update(id, () => ({ status: event.refused ? "refused" : "done", finishedAt: Date.now() }));
          } else if (event.type === "error") {
            ended = true;
            update(id, () => ({ status: "failed", error: event.message, finishedAt: Date.now() }));
          }
        },
        controller.signal,
      );
      if (!ended) {
        update(id, () => ({ status: "failed", error: "The answer stopped before it finished. Try again.", finishedAt: Date.now() }));
      }
    } catch (e) {
      if (controller.signal.aborted) {
        update(id, () => ({ status: "stopped", finishedAt: Date.now() }));
      } else {
        const message = e instanceof AskError ? e.message : "Can't reach the server. Try again in a moment.";
        update(id, () => ({ status: "failed", error: message, finishedAt: Date.now() }));
      }
    }
  }

  function onSubmit(event?: React.FormEvent) {
    event?.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setQuestion("");
    void ask(text);
  }

  function retry(turn: Turn) {
    setTurns((all) => all.filter((t) => t.id !== turn.id));
    void ask(turn.question);
  }

  function activate(turnId: number, n: number | null) {
    setActiveTurn(turnId);
    setActiveSource(n);
  }

  if (repos.error) return <p role="alert" className="text-sm font-medium">{repos.error.message}</p>;
  if (!repos.data) return <p className="text-sm">Loading…</p>;
  if (!repo) {
    return (
      <div className="flex flex-col gap-3">
        <p>This repository was not found. It may have been deleted.</p>
        <Link href="/dashboard" className="text-link underline underline-offset-2">
          Back to repositories
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <Link href="/dashboard" className="inline-flex items-center gap-1 self-start text-sm underline-offset-2 hover:underline">
          <ArrowLeft className="size-4" aria-hidden /> Repositories
        </Link>
        <h1 className="truncate font-mono text-xl font-semibold">{repo.name}</h1>
        <p className="text-xs">
          {repo.chunk_count} chunks
          {repo.commit_sha && <> · commit <span className="font-mono">{repo.commit_sha.slice(0, 7)}</span></>}
        </p>
      </div>

      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <section aria-label="Conversation" className="flex min-w-0 flex-col gap-8">
          {turns.length === 0 && (
            <p className="max-w-[60ch] border-t border-rule pt-4 text-sm leading-6">
              Ask about a function, class or file by name for the best results. Each question is answered on its
              own, with no memory of earlier ones.
            </p>
          )}
          {turns.map((turn, i) => (
            <div key={turn.id} ref={i === turns.length - 1 ? lastTurnRef : undefined} className="scroll-mt-4">
              <TurnView
                turn={turn}
                repo={repo}
                activeSource={activeTurn === turn.id ? activeSource : null}
                onActivate={(n) => activate(turn.id, n)}
                onRetry={() => retry(turn)}
              />
            </div>
          ))}

          <form onSubmit={onSubmit} className="sticky bottom-0 flex flex-col gap-2 bg-paper pb-4 pt-2">
            <label htmlFor="question" className="sr-only">
              Your question
            </label>
            <textarea
              id="question"
              rows={2}
              maxLength={MAX_QUESTION}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  onSubmit();
                }
              }}
              placeholder="Ask a question about this repository"
              className="w-full resize-y rounded-md border border-edge bg-transparent px-3 py-2 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-link"
            />
            <div className="flex items-center justify-between gap-3 text-xs">
              <span>
                Enter to send, Shift + Enter for a new line
                {question.length > MAX_QUESTION - 100 && ` · ${MAX_QUESTION - question.length} characters left`}
              </span>
              {busy ? (
                <Button variant="secondary" size="sm" onClick={() => abort.current?.abort()}>
                  <Square className="size-3.5" aria-hidden /> Stop
                </Button>
              ) : (
                <Button type="submit" size="sm" disabled={!question.trim()}>
                  Ask
                </Button>
              )}
            </div>
          </form>
        </section>

        <aside aria-label="Sources" className="sticky top-4 hidden min-w-0 flex-col gap-3 lg:flex">
          <h2 className="font-semibold">Sources</h2>
          {!shownTurn && <p className="text-sm">The code behind an answer appears here.</p>}
          {shownTurn && shownTurn.status === "searching" && <p className="text-sm">Searching the code…</p>}
          {shownTurn && shownTurn.sources.length > 0 && (
            <>
              <p className="truncate text-xs" title={shownTurn.question}>
                For: {shownTurn.question}
              </p>
              <SourcesList
                repo={repo}
                sources={shownTurn.sources}
                activeSource={activeSource}
                onActivate={(n) => setActiveSource(n)}
              />
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
