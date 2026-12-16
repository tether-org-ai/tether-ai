import { describe, expect, it } from "vitest";

import { activeFilterCount, parseSessionSearch } from "./sessions";

describe("parseSessionSearch", () => {
  it("gives the defaults for a bare address", () => {
    expect(parseSessionSearch({})).toEqual({
      agent: [],
      account: [],
      project: [],
      model: [],
      sort: "updated",
      order: "desc",
    });
  });

  it("reads lists, single values, days, sort and order", () => {
    expect(
      parseSessionSearch({
        agent: ["claude", "codex"],
        account: "me@example.com",
        project: ["/work/a"],
        model: [],
        after: "2026-01-02",
        before: "2026-02-03",
        sort: "size",
        order: "asc",
      }),
    ).toEqual({
      agent: ["claude", "codex"],
      account: ["me@example.com"],
      project: ["/work/a"],
      model: [],
      after: "2026-01-02",
      before: "2026-02-03",
      sort: "size",
      order: "asc",
    });
  });

  it("drops what it cannot read instead of failing, so a bad link still opens", () => {
    expect(
      parseSessionSearch({
        agent: [1, null, "", "claude", "claude"],
        after: "yesterday",
        before: "2026-02-31x",
        sort: "colour",
        order: "sideways",
        model: { a: 1 },
      }),
    ).toEqual({ agent: ["claude"], account: [], project: [], model: [], sort: "updated", order: "desc" });
  });

  it("sorts titles A to Z unless told otherwise", () => {
    expect(parseSessionSearch({ sort: "title" }).order).toBe("asc");
    expect(parseSessionSearch({ sort: "title", order: "desc" }).order).toBe("desc");
  });
});

describe("activeFilterCount", () => {
  it("counts each chosen value and each end of the dates", () => {
    expect(activeFilterCount(parseSessionSearch({}))).toBe(0);
    expect(
      activeFilterCount(parseSessionSearch({ agent: ["a", "b"], project: ["p"], after: "2026-01-01", sort: "size" })),
    ).toBe(4);
  });
});
