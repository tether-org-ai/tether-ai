import { describe, expect, it } from "vitest";

import { complete, suggest, tokenAt, type FilterChoices, type Suggestion } from "./suggestions";

const CHOICES: FilterChoices = {
  agents: [
    { value: "claude", name: "Claude", count: 39 },
    { value: "codex", name: "Codex", count: 5 },
    { value: "cursor-cli", name: "Cursor CLI", count: 2 },
  ],
  accounts: [
    { value: "work@x.com", name: "Work", count: 26 },
    { value: "Third-party inference", name: null, count: 4 },
  ],
  projects: [
    { value: "tether-ai", name: null, count: 14 },
    { value: "billing-api", name: null, count: 5 },
    { value: "api", name: null, count: 7 },
  ],
};
const NOW = Date.parse("2026-12-27T12:00:00Z");

/** The suggestions with the caret at `|`, or at the end. */
function at(marked: string) {
  const caret = marked.includes("|") ? marked.indexOf("|") : marked.length;
  const text = marked.replace("|", "");
  return { text, ...suggest(text, caret, CHOICES, NOW) };
}
const inserts = (marked: string) => at(marked).items.map((item) => item.insert);

function pick(marked: string, insert: string): string {
  const { text, token, items } = at(marked);
  const item = items.find((candidate): candidate is Suggestion => candidate.insert === insert);
  if (item === undefined) throw new Error(`${insert} is not offered for ${marked}`);
  const next = complete(text, token, item);
  return `${next.text.slice(0, next.caret)}|${next.text.slice(next.caret)}`;
}

describe("tokenAt", () => {
  it("reads the piece of the query the caret is in, as the server splits it", () => {
    expect(tokenAt("limit agent:co", 14)).toEqual({ start: 6, end: 14, key: "agent", typed: "co" });
    expect(tokenAt("limit agent:codex now", 14)).toEqual({ start: 6, end: 17, key: "agent", typed: "co" });
    expect(tokenAt("Agent:x", 7)?.key).toBe("agent");
    expect(tokenAt('project:"my re', 14)).toEqual({ start: 0, end: 14, key: "project", typed: "my re" });
    expect(tokenAt('project:"my repo" x', 17)).toEqual({ start: 0, end: 17, key: "project", typed: "my repo" });
  });

  it("knows a plain word from a filter", () => {
    expect(tokenAt("http://x", 8)).toEqual({ start: 0, end: 8, key: null, typed: "http://x" });
    expect(tokenAt("foo:bar", 7)?.key).toBeNull();
  });

  it("takes a caret past the end, left from a longer text, as the end", () => {
    expect(tokenAt("", 9)).toBeNull();
    expect(tokenAt("limit", 20)).toEqual({ start: 0, end: 5, key: null, typed: "limit" });
    expect(tokenAt("agent:co", 20)).toEqual({ start: 0, end: 8, key: "agent", typed: "co" });
    expect(suggest("limit ", 20, CHOICES, NOW).items).toEqual([]);
  });

  it("is nothing between words, before a word, or inside an exact phrase", () => {
    expect(tokenAt("limit ", 6)).toBeNull();
    expect(tokenAt("limit agent:x", 6)).toBeNull();
    expect(tokenAt('"agent:co', 9)).toBeNull();
    expect(tokenAt('"rate agent:co" x', 14)).toBeNull();
  });
});

describe("suggest", () => {
  it("offers every value once the colon is typed, with what else it is known as and its count", () => {
    expect(inserts("agent:")).toEqual(["agent:claude", "agent:codex", "agent:cursor-cli"]);
    expect(at("agent:").items[2]).toMatchObject({ label: "cursor-cli", detail: "Cursor CLI", count: 2, done: true });
    expect(at("agent:").items[0]?.detail, "a name that only repeats the value is left out").toBeUndefined();
    expect(inserts("project:")).toEqual(["project:tether-ai", "project:billing-api", "project:api"]);
  });

  it("narrows by the value or the name, in any case, what starts with the text first", () => {
    expect(inserts("agent:CO")).toEqual(["agent:codex"]);
    expect(inserts("project:api")).toEqual(["project:api", "project:billing-api"]);
    expect(inserts("account:work")).toEqual(["account:work@x.com"]);
    expect(inserts("account:inference")).toEqual(['account:"Third-party inference"']);
    expect(inserts('account:"third-party inf')).toEqual(['account:"Third-party inference"']);
    expect(inserts("agent:zzz")).toEqual([]);
  });

  it("has nothing left to offer for a value that is complete", () => {
    expect(inserts("agent:codex")).toEqual([]);
    expect(inserts('account:"Third-party inference"')).toEqual([]);
  });

  it("offers days for after:, as dates", () => {
    expect(at("after:").items.map((item) => [item.label, item.insert])).toEqual([
      ["Today", "after:2026-12-27"],
      ["Last 7 days", "after:2026-12-20"],
      ["Last 30 days", "after:2026-11-27"],
      ["Last 90 days", "after:2026-09-28"],
    ]);
    expect(inserts("after:2026-12")).toEqual(["after:2026-12-27", "after:2026-12-20"]);
    expect(inserts("after:last")).toHaveLength(3);
  });

  it("offers who said it for role:", () => {
    expect(inserts("role:")).toEqual(["role:user", "role:assistant", "role:tool"]);
    expect(inserts("role:you")).toEqual(["role:user"]);
  });

  it("offers the filters themselves for an empty box, and for the start of one", () => {
    const all = ["agent:", "account:", "project:", "after:", "role:"];
    expect(inserts("")).toEqual(all);
    expect(at("").items.every((item) => !item.done && item.detail !== undefined)).toBe(true);
    expect(inserts("limit pro")).toEqual(["project:"]);
    expect(inserts("AC")).toEqual(["account:"]);
  });

  it("stays out of the way of ordinary words", () => {
    for (const text of ["a", "limit", "limit ", "the project is", "http://x", '"agent:']) {
      expect(inserts(text), text).toEqual([]);
    }
  });

  it("offers nothing yet while the values are on their way, but knows the days and roles by itself", () => {
    expect(suggest("agent:", 6, undefined, NOW).items).toEqual([]);
    expect(suggest("role:", 5, undefined, NOW).items).toHaveLength(3);
  });
});

describe("complete", () => {
  it("replaces the piece being typed and leaves the caret ready for the next word", () => {
    expect(pick("agent:co", "agent:codex")).toBe("agent:codex |");
    expect(pick("limit agent:", "agent:claude")).toBe("limit agent:claude |");
    expect(pick("account:inf", 'account:"Third-party inference"')).toBe('account:"Third-party inference" |');
  });

  it("keeps what comes after it", () => {
    expect(pick("agent:co| rate limit", "agent:codex")).toBe("agent:codex |rate limit");
    expect(pick("agent:cl|xyz rate", "agent:claude")).toBe("agent:claude |rate");
  });

  it("puts the caret after the colon of a filter's name, where its value goes", () => {
    expect(pick("limit pro", "project:")).toBe("limit project:|");
    expect(pick("", "agent:")).toBe("agent:|");
    expect(pick("ag| limit", "agent:")).toBe("agent:| limit");
  });
});
