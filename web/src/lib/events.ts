import type { QueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

export type StreamState = "connecting" | "live" | "lost";

/** How long the stream may be down before the page says so. A restart of the server is over sooner than this. */
export const GRACE_MS = 10_000;
/** How long to wait before opening the stream again after the browser gave up on it. */
export const REOPEN_MS = 5_000;

/**
 * Which queries an event makes stale. Query keys start with their family (`["sessions", ...]`), so one prefix
 * covers a list and every session's detail. `auth` is never refetched by an event: only a sign-in changes it.
 */
const FAMILIES: Readonly<Record<string, readonly string[]>> = {
  "index.changed": ["sessions", "search", "skills", "mcp", "accounts", "system"],
  "job.progress": ["jobs"],
  "job.done": ["jobs", "sessions", "search", "skills", "mcp", "accounts", "system"],
  warning: ["system"],
  "watcher.degraded": ["system"],
  "watcher.recovered": ["system"],
};

function invalidateEverything(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "auth" });
}

/**
 * One `EventSource` on `/api/events` (SDD 13.5). It marks the affected queries stale, and reports whether events are
 * arriving. After any gap (the stream was down, or the server said it dropped events) everything is refetched, since
 * a missed event cannot be told apart from none.
 *
 * `EventSource` is looked up when the stream opens, so a test can replace it.
 */
export function connectEvents(queryClient: QueryClient, onState: (state: StreamState) => void): () => void {
  let source: EventSource | null = null;
  let grace: ReturnType<typeof setTimeout> | undefined;
  let reopen: ReturnType<typeof setTimeout> | undefined;
  let everLive = false;
  let gap = false;
  let stopped = false;

  function lostSoon(): void {
    gap = true;
    grace ??= setTimeout(() => {
      onState("lost");
    }, GRACE_MS);
  }

  function open(): void {
    const stream = new EventSource("/api/events");
    source = stream;
    stream.addEventListener("ready", () => {
      clearTimeout(grace);
      grace = undefined;
      onState("live");
      if (everLive && gap) invalidateEverything(queryClient);
      everLive = true;
      gap = false;
    });
    stream.addEventListener("dropped", () => {
      invalidateEverything(queryClient);
    });
    for (const [type, families] of Object.entries(FAMILIES)) {
      stream.addEventListener(type, () => {
        for (const family of families) void queryClient.invalidateQueries({ queryKey: [family] });
      });
    }
    stream.addEventListener("error", () => {
      lostSoon();
      if (stream.readyState !== EventSource.CLOSED) return; // the browser is trying again by itself
      // The browser gave up: a refused sign-in, or a server error. Asking for the status finds out which: a refused
      // sign-in sends the person to the sign-in screen (see `createApp`), anything else is tried again shortly.
      void queryClient.invalidateQueries({ queryKey: ["system", "status"] });
      if (!stopped) {
        reopen = setTimeout(open, REOPEN_MS);
      }
    });
  }

  open();
  return () => {
    stopped = true;
    clearTimeout(grace);
    clearTimeout(reopen);
    source?.close();
  };
}

/** Keeps the stream open while the component is on screen. Mount it once, in the shell: one stream per tab. */
export function useEventStream(queryClient: QueryClient): StreamState {
  const [state, setState] = useState<StreamState>("connecting");
  useEffect(() => connectEvents(queryClient, setState), [queryClient]);
  return state;
}
