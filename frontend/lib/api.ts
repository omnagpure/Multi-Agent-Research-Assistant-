// Talks to the FastAPI backend: a health check and the streaming research run.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

// Backend on this computer? Then "free hosting is waking up" messages would be misleading.
export const IS_LOCAL = /\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(API_URL);

export type AgentName = "planner" | "researcher" | "writer" | "critic";

export type Source = { id: number; url: string; title: string };

// The events the backend sends; see backend/app/main.py.
export type StreamEvent =
  | { type: "status"; agent: AgentName; message: string } // an agent started working
  | { type: "agent"; agent: AgentName; message: string; data: Record<string, unknown> } // an agent finished
  | {
      type: "result";
      report: string;
      markdown: string;
      sources: Source[];
      revisions: number;
      approved: boolean;
    }
  | { type: "error"; message: string };

/** True if the backend answers /health. Render's free server sleeps, so the first call can take ~a minute. */
export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/health`, { cache: "no-store" });
    return response.ok;
  } catch {
    return false;
  }
}

/**
 * Start a research run and call onEvent for every event the server streams.
 *
 * Why not the browser's EventSource? It can only send GET requests, and we need
 * to POST the topic. So we read the response body as a stream ourselves and
 * split it into SSE messages: each message is "data: {...}" lines ending in a blank line.
 */
export async function streamResearch(
  topic: string,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_URL}/api/research`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic }),
    signal,
  });

  if (!response.ok || !response.body) {
    throw new Error(await errorMessage(response));
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;

    // A network chunk can end in the middle of a message, so keep the last,
    // possibly incomplete, piece in the buffer for the next round.
    const messages = buffer.split(/\r?\n\r?\n/);
    buffer = messages.pop() ?? "";

    for (const message of messages) {
      const data = message
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trimStart())
        .join("\n");
      if (data) onEvent(JSON.parse(data) as StreamEvent); // lines starting with ":" are keep-alive pings
    }
  }
}

async function errorMessage(response: Response): Promise<string> {
  if (response.status === 422) return "Please enter a topic between 5 and 200 characters.";
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail; // e.g. the rate-limit message
  } catch {
    // body wasn't JSON; fall through
  }
  return `The server returned an error (${response.status}). Please try again.`;
}
