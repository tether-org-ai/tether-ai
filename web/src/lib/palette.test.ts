import { describe, expect, it } from "vitest";

import { buildItems } from "./palette";
import { suggest } from "./suggestions";

const found = [
  { key: "a", title: "Fix the limiter", detail: "Claude · tether · 2 hours ago" },
  { key: "b", title: null, detail: "Codex" },
];

describe("buildItems", () => {
  it("lists the screens alone when nothing is typed", () => {
    const all = [
      "screen:/",
      "screen:/search",
      "screen:/skills",
      "screen:/mcp",
      "screen:/accounts",
      "screen:/history",
      "screen:/settings",
      "screen:/welcome",
      "action:sign-out",
    ];
    expect(buildItems("", found).map((item) => item.id)).toEqual(all);
    expect(buildItems("   ", found).map((item) => item.id)).toEqual(all);
  });

  it("keeps the screens that match, whatever the case", () => {
    expect(buildItems("SEA", []).map((item) => item.id)).toEqual(["screen:/search", "search"]);
    expect(buildItems("sess", []).map((item) => item.id)).toEqual(["screen:/", "search"]);
    expect(buildItems("mcp", []).map((item) => item.id)).toEqual(["screen:/mcp", "search"]);
    expect(buildItems("acc", []).map((item) => item.id)).toEqual(["screen:/accounts", "search"]);
    expect(buildItems("hist", []).map((item) => item.id)).toEqual(["screen:/history", "search"]);
    expect(buildItems("welc", []).map((item) => item.id)).toEqual(["screen:/welcome", "search"]);
  });

  it("offers Sign out, as the account menu does", () => {
    expect(buildItems("sign", []).map((item) => item.id)).toEqual(["action:sign-out", "search"]);
    expect(buildItems("OUT", []).at(0)).toMatchObject({ kind: "action", action: "sign-out", label: "Sign out" });
  });

  it("puts the sessions found after the screens, and the search of everything last", () => {
    const items = buildItems("se", found);
    // "se" is in Sessions, Search, MCP servers and Settings, not in Skills or Accounts.
    expect(items.map((item) => item.kind)).toEqual([
      "screen",
      "screen",
      "screen",
      "screen",
      "session",
      "session",
      "search",
    ]);
    expect(items[4]).toMatchObject({ label: "Fix the limiter", sessionKey: "a" });
    expect(items[5]).toMatchObject({ label: "Untitled session", sessionKey: "b" });
    expect(items[6]).toMatchObject({ q: "se", label: "Search all sessions for “se”" });
  });

  it("searches for the text as typed, trimmed", () => {
    expect(buildItems("  rate limit ", []).at(-1)).toMatchObject({ kind: "search", q: "rate limit" });
  });

  it("puts the values of a filter being typed first, and not the filters' names, which are screens' names too", () => {
    const choices = { agents: [{ value: "codex", name: "Codex", count: 5 }], accounts: [], projects: [] };
    const items = buildItems("agent:co", found, suggest("agent:co", 8, choices).items);
    expect(items.map((item) => item.kind)).toEqual(["filter", "session", "session", "search"]);
    expect(items[0]).toMatchObject({ label: "codex" });
    expect(buildItems("acc", [], suggest("acc", 3, choices).items).map((item) => item.id)).toEqual([
      "screen:/accounts",
      "search",
    ]);
  });
});
