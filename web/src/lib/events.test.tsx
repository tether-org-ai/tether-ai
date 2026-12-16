import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FakeEventSource, latestStream } from "../test-event-source";
import { connectEvents, GRACE_MS, REOPEN_MS, useEventStream, type StreamState } from "./events";

const latest = latestStream;

function setup() {
  const queryClient = new QueryClient();
  const invalidated: unknown[] = [];
  vi.spyOn(queryClient, "invalidateQueries").mockImplementation((filters) => {
    invalidated.push(filters?.queryKey ?? "everything");
    return Promise.resolve();
  });
  const states: StreamState[] = [];
  const close = connectEvents(queryClient, (state) => states.push(state));
  return { queryClient, invalidated, states, close };
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("connectEvents", () => {
  it("opens one stream on /api/events and is live after ready, without refetching anything", () => {
    const { invalidated, states } = setup();
    expect(FakeEventSource.instances).toHaveLength(1);
    expect(latest().url).toBe("/api/events");
    latest().emit("ready");
    expect(states).toEqual(["live"]);
    expect(invalidated).toEqual([]);
  });

  it("marks the lists and the status stale when the index changed", () => {
    const { invalidated } = setup();
    latest().emit("ready");
    latest().emit("index.changed");
    expect(invalidated).toEqual([["sessions"], ["search"], ["skills"], ["mcp"], ["accounts"], ["system"]]);
  });

  it("marks only jobs stale on progress, and the data too when a job is done", () => {
    const { invalidated } = setup();
    latest().emit("job.progress");
    expect(invalidated).toEqual([["jobs"]]);
    invalidated.length = 0;
    latest().emit("job.done");
    expect(invalidated[0]).toEqual(["jobs"]);
    expect(invalidated).toContainEqual(["sessions"]);
  });

  it("refreshes the status on warnings and watcher changes", () => {
    const { invalidated } = setup();
    latest().emit("warning");
    latest().emit("watcher.degraded");
    latest().emit("watcher.recovered");
    expect(invalidated).toEqual([["system"], ["system"], ["system"]]);
  });

  it("refetches everything but the sign-in after a dropped notice", () => {
    const queryClient = new QueryClient();
    const spy = vi.spyOn(queryClient, "invalidateQueries");
    queryClient.setQueryData(["sessions", "list"], 1);
    queryClient.setQueryData(["auth", "status"], 2);
    connectEvents(queryClient, () => undefined);
    latest().emit("dropped");
    const { predicate } = spy.mock.calls[0]?.[0] ?? {};
    expect(
      queryClient
        .getQueryCache()
        .findAll({ predicate })
        .map((query) => query.queryKey[0]),
    ).toEqual(["sessions"]);
  });

  it("keeps quiet through a short break, then says events are not arriving", () => {
    const { states } = setup();
    latest().emit("ready");
    latest().fail();
    vi.advanceTimersByTime(GRACE_MS - 1);
    expect(states).toEqual(["live"]);
    vi.advanceTimersByTime(1);
    expect(states).toEqual(["live", "lost"]);
  });

  it("is live again and refetches everything when the stream comes back after a gap", () => {
    const { states, invalidated } = setup();
    latest().emit("ready");
    latest().fail();
    vi.advanceTimersByTime(GRACE_MS);
    latest().emit("ready");
    expect(states).toEqual(["live", "lost", "live"]);
    expect(invalidated).toEqual(["everything"]);
  });

  it("cancels the warning when the stream returns in time, and still refetches", () => {
    const { states, invalidated } = setup();
    latest().emit("ready");
    latest().fail();
    vi.advanceTimersByTime(GRACE_MS / 2);
    latest().emit("ready");
    vi.advanceTimersByTime(GRACE_MS);
    expect(states).toEqual(["live", "live"]);
    expect(invalidated).toEqual(["everything"]);
  });

  it("asks for the status and opens a new stream when the browser gave up", () => {
    const { invalidated } = setup();
    latest().emit("ready");
    latest().fail(true);
    expect(invalidated).toEqual([["system", "status"]]);
    expect(FakeEventSource.instances).toHaveLength(1);
    vi.advanceTimersByTime(REOPEN_MS);
    expect(FakeEventSource.instances).toHaveLength(2);
  });

  it("closes the stream and every timer when the page is left", () => {
    const { close } = setup();
    latest().emit("ready");
    latest().fail(true);
    close();
    expect(latest().closed).toBe(true);
    vi.advanceTimersByTime(REOPEN_MS + GRACE_MS);
    expect(FakeEventSource.instances).toHaveLength(1);
  });
});

describe("useEventStream", () => {
  it("starts connecting, follows the stream and closes with the component", () => {
    const queryClient = new QueryClient();
    const { result, unmount } = renderHook(() => useEventStream(queryClient));
    expect(result.current).toBe("connecting");
    act(() => {
      latest().emit("ready");
    });
    expect(result.current).toBe("live");
    act(() => {
      latest().fail();
      vi.advanceTimersByTime(GRACE_MS);
    });
    expect(result.current).toBe("lost");
    unmount();
    expect(latest().closed).toBe(true);
  });
});
