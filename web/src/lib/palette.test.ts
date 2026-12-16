import { describe, expect, it } from "vitest";

import { buildItems } from "./palette";

const found = [
  { key: "a", title: "Fix the limiter", detail: "Claude · tether · 2 hours ago" },
  { key: "b", title: null, detail: "Codex" },
];

describe("buildItems", () => {
  it("lists the screens alone when nothing is typed", () => {
    expect(buildItems("", found).map((item) => item.id)).toEqual(["screen:/", "screen:/search"]);
    expect(buildItems("   ", found).map((item) => item.id)).toEqual(["screen:/", "screen:/search"]);
  });

  it("keeps the screens that match, whatever the case", () => {
    expect(buildItems("SEA", []).map((item) => item.id)).toEqual(["screen:/search", "search"]);
    expect(buildItems("sess", []).map((item) => item.id)).toEqual(["screen:/", "search"]);
  });

  it("puts the sessions found after the screens, and the search of everything last", () => {
    const items = buildItems("se", found);
    expect(items.map((item) => item.kind)).toEqual(["screen", "screen", "session", "session", "search"]);
    expect(items[2]).toMatchObject({ label: "Fix the limiter", sessionKey: "a" });
    expect(items[3]).toMatchObject({ label: "Untitled session", sessionKey: "b" });
    expect(items[4]).toMatchObject({ q: "se", label: "Search all sessions for “se”" });
  });

  it("searches for the text as typed, trimmed", () => {
    expect(buildItems("  rate limit ", []).at(-1)).toMatchObject({ kind: "search", q: "rate limit" });
  });
});
