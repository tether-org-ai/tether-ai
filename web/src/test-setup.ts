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
