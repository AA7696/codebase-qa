/** A source as /ask/stream sends it (see prepare_answer in app/rag_db.py). */
export type Source = {
  file: string;
  name: string;
  start: number;
  end: number;
  via: "search" | "context";
};

export type TurnStatus = "searching" | "reading" | "streaming" | "done" | "refused" | "failed" | "stopped";

/** One question and its answer, kept only while the page is open. */
export type Turn = {
  id: number;
  question: string;
  status: TurnStatus;
  sources: Source[];
  text: string;
  error: string | null;
  startedAt: number;
  finishedAt: number | null;
};

export function isBusy(turn: Turn): boolean {
  return turn.status === "searching" || turn.status === "reading" || turn.status === "streaming";
}
