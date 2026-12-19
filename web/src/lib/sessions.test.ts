import { describe, expect, it } from "vitest";

import { activeFilterCount, daysAgo, parseSessionSearch, rangeLabel } from "./sessions";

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

const NOW = Date.parse("2026-12-16T15:00:00Z");

describe("daysAgo", () => {
  it("is the day, in UTC, that many days before now", () => {
    expect(daysAgo(30, NOW)).toBe("2026-11-16");
    expect(daysAgo(7, NOW)).toBe("2026-12-09");
    expect(daysAgo(90, NOW)).toBe("2026-09-17");
  });
});

describe("rangeLabel", () => {
  const base = parseSessionSearch({});
  it("names the presets, and says any time when there is no range", () => {
    expect(rangeLabel(base, NOW)).toBe("Any time");
    expect(rangeLabel({ ...base, after: "2026-11-16" }, NOW)).toBe("Last 30 days");
    expect(rangeLabel({ ...base, after: "2026-12-09" }, NOW)).toBe("Last 7 days");
    expect(rangeLabel({ ...base, after: "2026-09-17" }, NOW)).toBe("Last 90 days");
  });
  it("writes any other range out as dates", () => {
    expect(rangeLabel({ ...base, after: "2026-11-01", before: "2026-11-30" }, NOW)).toBe("Nov 1 – Nov 30, 2026");
    expect(rangeLabel({ ...base, after: "2026-11-01" }, NOW)).toBe("From Nov 1, 2026");
    expect(rangeLabel({ ...base, before: "2026-11-30" }, NOW)).toBe("Until Nov 30, 2026");
  });
});

describe("the shared filter", () => {
  it("is on only when the address says so, and counts as a filter", async () => {
    const { parseSessionSearch, activeFilterCount } = await import("./sessions");
    expect(parseSessionSearch({}).shared).toBeUndefined();
    expect(parseSessionSearch({ shared: "nope" }).shared).toBeUndefined();
    const on = parseSessionSearch({ shared: "true" });
    expect(on.shared).toBe(true);
    expect(activeFilterCount(on)).toBe(1);
  });
});
