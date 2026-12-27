import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import { FakeEventSource } from "./test-event-source";

// Vitest has no globals here, so Testing Library cannot clean up after a test by itself.
afterEach(() => {
  cleanup();
});

// jsdom has no EventSource. Every test gets one that never connects, unless it asks for its own.
beforeEach(() => {
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});

// jsdom lays nothing out, so every element would be 0 by 0 and a virtual list would render no rows at all.
beforeEach(() => {
  vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(600);
  vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(1000);
});

// Nor does it scroll: a list that keeps its highlighted line in view calls this on every arrow key.
beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});
