import { describe, expect, it } from "vitest";

import { buildQuery, filtersOf, type ParsedQuery } from "./search";

const parsed = (extra: Partial<ParsedQuery> = {}): ParsedQuery => ({
  terms: [],
  agents: [],
  accounts: [],
  projects: [],
  after: null,
  ...extra,
});

describe("filtersOf", () => {
  it("lists every filter in the order the box shows them", () => {
    expect(
      filtersOf(
        parsed({ agents: ["claude", "codex"], accounts: ["me@x.com"], projects: ["billing"], after: "2026-11-01" }),
      ),
    ).toEqual([
      { key: "agent", value: "claude" },
      { key: "agent", value: "codex" },
      { key: "account", value: "me@x.com" },
      { key: "project", value: "billing" },
      { key: "after", value: "2026-11-01" },
    ]);
    expect(filtersOf(parsed())).toEqual([]);
  });
});

describe("buildQuery", () => {
  const full = parsed({
    terms: [
      { text: "refresh", phrase: false },
      { text: "rate limit", phrase: true },
    ],
    agents: ["codex"],
    projects: ["my repo"],
    after: "2026-11-01",
  });

  it("writes words, quoted phrases and filters, as the server reads them", () => {
    expect(buildQuery(full)).toBe('refresh "rate limit" agent:codex project:"my repo" after:2026-11-01');
  });

  it("leaves out the one filter asked to go, and only that one", () => {
    expect(buildQuery(full, { key: "agent", value: "codex" })).toBe(
      'refresh "rate limit" project:"my repo" after:2026-11-01',
    );
    expect(buildQuery(full, { key: "after", value: "2026-11-01" })).toBe(
      'refresh "rate limit" agent:codex project:"my repo"',
    );
    expect(buildQuery(full, { key: "agent", value: "other" })).toBe(buildQuery(full));
  });

  it("is empty for an empty query", () => {
    expect(buildQuery(parsed())).toBe("");
  });
});
