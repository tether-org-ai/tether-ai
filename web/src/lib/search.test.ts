import { describe, expect, it } from "vitest";

import { buildQuery, filtersOf, withChoice, withFilter, type ParsedQuery } from "./search";

const parsed = (extra: Partial<ParsedQuery> = {}): ParsedQuery => ({
  terms: [],
  agents: [],
  accounts: [],
  projects: [],
  after: null,
  roles: [],
  ...extra,
});

describe("filtersOf", () => {
  it("lists every filter in the order the box shows them", () => {
    expect(
      filtersOf(
        parsed({
          agents: ["claude", "codex"],
          accounts: ["me@x.com"],
          projects: ["billing"],
          after: "2026-11-01",
          roles: ["user", "tool"],
        }),
      ),
    ).toEqual([
      { key: "agent", value: "claude" },
      { key: "agent", value: "codex" },
      { key: "account", value: "me@x.com" },
      { key: "project", value: "billing" },
      { key: "after", value: "2026-11-01" },
      { key: "role", value: "user" },
      { key: "role", value: "tool" },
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
    roles: ["assistant"],
  });

  it("writes words, quoted phrases and filters, as the server reads them", () => {
    expect(buildQuery(full)).toBe('refresh "rate limit" agent:codex project:"my repo" after:2026-11-01 role:assistant');
  });

  it("leaves out the one filter asked to go, and only that one", () => {
    expect(buildQuery(full, { key: "agent", value: "codex" })).toBe(
      'refresh "rate limit" project:"my repo" after:2026-11-01 role:assistant',
    );
    expect(buildQuery(full, { key: "after", value: "2026-11-01" })).toBe(
      'refresh "rate limit" agent:codex project:"my repo" role:assistant',
    );
    expect(buildQuery(full, { key: "role", value: "assistant" })).toBe(
      'refresh "rate limit" agent:codex project:"my repo" after:2026-11-01',
    );
    expect(buildQuery(full, { key: "agent", value: "other" })).toBe(buildQuery(full));
  });

  it("is empty for an empty query", () => {
    expect(buildQuery(parsed())).toBe("");
  });
});

describe("withChoice", () => {
  const terms = [{ text: "token", phrase: false }];
  const options = ["claude", "codex", "cursor"];

  it("with no filter every choice is ticked, so unticking one keeps the others", () => {
    expect(withChoice(parsed({ terms }), "agent", options, ["claude", "cursor"])).toBe(
      "token agent:claude agent:cursor",
    );
  });

  it("ticking a value adds it to the filter", () => {
    expect(withChoice(parsed({ terms, agents: ["codex"] }), "agent", options, ["codex", "cursor"])).toBe(
      "token agent:codex agent:cursor",
    );
  });

  it("ticking the last missing value, or unticking the last ticked one, leaves no filter at all", () => {
    expect(withChoice(parsed({ terms, agents: ["claude", "codex"] }), "agent", options, options)).toBe("token");
    expect(withChoice(parsed({ terms, agents: ["codex"] }), "agent", options, [])).toBe("token");
  });

  it("changes only its own kind of filter and keeps the words, the other filters and the date", () => {
    const query = parsed({ terms, projects: ["billing"], after: "2026-11-01", roles: ["user"] });
    expect(withChoice(query, "role", ["user", "assistant", "tool"], ["user", "tool"])).toBe(
      "token project:billing after:2026-11-01 role:user role:tool",
    );
    expect(withChoice(query, "project", ["billing", "gateway"], ["billing", "gateway"])).toBe(
      "token after:2026-11-01 role:user",
    );
  });

  it("quotes a value with a space", () => {
    expect(withChoice(parsed(), "project", ["my repo", "other"], ["my repo"])).toBe('project:"my repo"');
  });
});

describe("withFilter", () => {
  it("sets one kind of filter to exactly the values given, and leaves the rest of the query as it was", () => {
    const query = parsed({ terms: [{ text: "token", phrase: false }], projects: ["a", "b"], agents: ["codex"] });
    expect(withFilter(query, "project", ["b", "c"])).toBe("token agent:codex project:b project:c");
    expect(withFilter(query, "project", [])).toBe("token agent:codex");
  });
});
