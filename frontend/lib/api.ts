import { createClient } from "@/lib/supabase/client";

// `key` stays the same when a streamed message is swapped for its saved copy, so React keeps it on screen.
export type Message = { id: string; role: "user" | "assistant"; content: string; created_at: string; key?: string };
export type Conversation = { id: string; title: string; created_at: string; updated_at: string };
export type CalendarEvent = { id: string; title: string; start: string; end: string; all_day: boolean; notes: string; kind: "event" | "task"; done: boolean; synced: boolean; updated_at: string };

/** A failed request: the HTTP status, and the server's own message when it sent one. */
export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

/** What to tell the user about a failure. `action` says what failed, for errors with no better reason. */
export function describeError(error: unknown, action: string): string {
  if (error instanceof ApiError && error.status === 429) return "Sarjy is getting too many requests right now. Please try again in a minute.";
  if (error instanceof ApiError && error.status === 401) return "Your session has ended. Please sign in again.";
  // fetch rejects with a TypeError when the network is down or the server can't be reached.
  if (error instanceof TypeError) return "Can’t reach Sarjy. Check your connection and try again.";
  return `${action} Please try again.`;
}

async function request(path: string, init: RequestInit): Promise<Response> {
  const { data } = await createClient().auth.getSession();
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL ?? ""}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${data.session?.access_token ?? ""}`,
      ...init.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    console.error(`${init.method ?? "GET"} ${path} failed: ${response.status}`, body);
    throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : "");
  }
  return response;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await request(path, init);
  return response.status === 204 ? (undefined as T) : response.json();
}

// Why an answer failed; the same values as `Failure` in backend/src/sarjy/errors.py.
export type Failure = "rate_limited" | "failed";

export type StreamEvent =
  | { type: "text"; text: string }
  | { type: "tool_start"; name: string }
  | { type: "tool_end"; name: string; ok: boolean }
  | { type: "heartbeat" }
  | { type: "slow" }
  | { type: "error"; reason: Failure }
  | { type: "done" };

// The server sends a heartbeat every 5 seconds while the run is alive.
const SLOW_AFTER_MS = 10_000;
const STALLED_AFTER_MS = 30_000;

/**
 * Hands over the server's events, one JSON object per line, as they arrive. Adds a `slow` event
 * after SLOW_AFTER_MS without progress. Fails on an `error` event, on STALLED_AFTER_MS without
 * any event, heartbeats included, and on a stream that ends without `done`.
 */
export async function streamEvents(path: string, init: RequestInit, onEvent: (event: StreamEvent) => void) {
  const controller = new AbortController();
  let slow: ReturnType<typeof setTimeout> | undefined;
  let stalled: ReturnType<typeof setTimeout> | undefined;
  function heard(progress: boolean) {
    clearTimeout(stalled);
    stalled = setTimeout(() => controller.abort(), STALLED_AFTER_MS);
    if (!progress) return;
    clearTimeout(slow);
    slow = setTimeout(() => onEvent({ type: "slow" }), SLOW_AFTER_MS);
  }
  heard(true);
  try {
    const response = await request(path, { ...init, signal: controller.signal });
    const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
    let partial = "";
    let finished = false;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (partial + value).split("\n");
      partial = lines.pop()!;
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line) as StreamEvent;
        if (event.type === "error") throw new ApiError(event.reason === "rate_limited" ? 429 : 500, "The server could not finish the answer.");
        if (event.type === "done") finished = true;
        heard(event.type !== "heartbeat");
        onEvent(event);
      }
    }
    if (!finished) throw new Error("The answer stopped before it finished.");
  } finally {
    clearTimeout(slow);
    clearTimeout(stalled);
  }
}
