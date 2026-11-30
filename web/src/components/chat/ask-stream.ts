import type { Source } from "@/components/chat/types";

/** The events /ask/stream sends, in this order: sources, token..., then done or error. */
export type StreamEvent =
  | { type: "sources"; sources: Source[] }
  | { type: "token"; text: string }
  | { type: "done"; refused: boolean }
  | { type: "error"; message: string };

export class AskError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/**
 * POST a question through the proxy and call onEvent for each server-sent event.
 * Throws AskError for HTTP errors (404, 422, ...); an aborted signal stops reading.
 */
export async function askStream(
  repoId: number,
  question: string,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch("/api/proxy/ask/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_id: repoId, question }),
    signal,
  });

  if (response.status === 401) {
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full load clears cached data
    window.location.assign("/login?reason=expired");
    throw new AskError(401, "Your session has ended. Log in again.");
  }
  if (!response.ok || !response.body) {
    const data = (await response.json().catch(() => null)) as { detail?: unknown; error?: unknown } | null;
    const message =
      typeof data?.detail === "string"
        ? data.detail
        : typeof data?.error === "string"
          ? data.error
          : "The question could not be sent. Try again.";
    throw new AskError(response.status, message);
  }

  // Server-sent events: blocks separated by a blank line, each with "data: <json>".
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      for (const line of block.split("\n")) {
        if (line.startsWith("data: ")) onEvent(JSON.parse(line.slice(6)) as StreamEvent);
      }
    }
  }
}
