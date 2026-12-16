import { describe, expect, it } from "vitest";

import {
  formatBytes,
  formatClock,
  formatCount,
  formatMoment,
  formatStarted,
  formatTokens,
  projectName,
  relativeShort,
  relativeTime,
  shortPath,
} from "./format";

const NOW = Date.parse("2026-12-16T12:00:00Z");
const ago = (seconds: number) => new Date(NOW - seconds * 1_000).toISOString();

describe("formatBytes", () => {
  it("uses the unit that keeps the number short", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1023)).toBe("1023 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(15 * 1024)).toBe("15 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
    expect(formatBytes(3 * 1024 ** 3)).toBe("3.0 GB");
    expect(formatBytes(5000 * 1024 ** 4)).toBe("5000 TB");
  });
});

describe("relativeTime", () => {
  it("says how long ago, in the largest sensible unit", () => {
    expect(relativeTime(ago(10), NOW)).toBe("just now");
    expect(relativeTime(ago(60), NOW)).toBe("1 minute ago");
    expect(relativeTime(ago(5 * 60), NOW)).toBe("5 minutes ago");
    expect(relativeTime(ago(2 * 3_600), NOW)).toBe("2 hours ago");
    expect(relativeTime(ago(86_400), NOW)).toBe("1 day ago");
    expect(relativeTime(ago(29 * 86_400), NOW)).toBe("29 days ago");
  });

  it("falls back to the day after a month, and to nothing for a bad date", () => {
    expect(relativeTime("2026-01-05T10:00:00Z", NOW)).toBe("Jan 5, 2026");
    expect(relativeTime("not a date", NOW)).toBe("");
    expect(relativeTime(new Date(NOW + 5_000).toISOString(), NOW)).toBe("just now");
  });
});

describe("the small helpers", () => {
  it("groups digits", () => {
    expect(formatCount(10000)).toBe("10,000");
  });

  it("shows a moment, or nothing for a bad one", () => {
    expect(formatMoment("2026-12-16T12:00:00Z")).toMatch(/2026/);
    expect(formatMoment("nope")).toBe("");
  });

  it("names a project by its last folder", () => {
    expect(projectName("/home/me/tether")).toBe("tether");
    expect(projectName("/home/me/tether/")).toBe("tether");
    expect(projectName("C:\\Users\\me\\tether")).toBe("tether");
    expect(projectName("/")).toBe("/");
    expect(projectName(null)).toBe("");
  });
});

describe("relativeShort", () => {
  it("is the table's way of saying when: short units, Yesterday, and weeks", () => {
    expect(relativeShort(ago(10), NOW)).toBe("just now");
    expect(relativeShort(ago(12 * 60), NOW)).toBe("12 min ago");
    expect(relativeShort(ago(3_600), NOW)).toBe("1 hour ago");
    expect(relativeShort(ago(2 * 3_600 + 59), NOW)).toBe("2 hours ago");
    expect(relativeShort(ago(30 * 3_600), NOW)).toBe("Yesterday");
    expect(relativeShort(ago(3 * 86_400), NOW)).toBe("3 days ago");
    expect(relativeShort(ago(7 * 86_400), NOW)).toBe("1 week ago");
    expect(relativeShort(ago(14 * 86_400), NOW)).toBe("2 weeks ago");
    expect(relativeShort(ago(45 * 86_400), NOW)).toBe("Nov 1, 2026");
    expect(relativeShort("not a date", NOW)).toBe("");
  });
});

describe("formatTokens", () => {
  it("writes thousands as 88k and millions as 1.2M, and nothing when unknown", () => {
    expect(formatTokens(null)).toBe("");
    expect(formatTokens(850)).toBe("850");
    expect(formatTokens(8_600)).toBe("9k");
    expect(formatTokens(88_000)).toBe("88k");
    expect(formatTokens(156_400)).toBe("156k");
    expect(formatTokens(1_240_000)).toBe("1.2M");
  });
});

describe("shortPath", () => {
  it("puts ~ for the home folder, whichever system it is on", () => {
    expect(shortPath("/home/yasser/code/billing-api")).toBe("~/code/billing-api");
    expect(shortPath("/Users/yasser/research/churn")).toBe("~/research/churn");
    expect(shortPath("C:\\Users\\yasser\\notes")).toBe("~\\notes");
    expect(shortPath("/work/tether")).toBe("/work/tether");
    expect(shortPath("/home/yasser")).toBe("~");
    expect(shortPath(null)).toBe("");
  });
});

describe("formatClock and formatStarted", () => {
  it("write the time of day as 09:12, and a start as Dec 8, 09:12 (24 hours, the reader's time zone)", () => {
    expect(formatClock("2026-12-08T09:12:00Z")).toMatch(/^\d{2}:\d{2}$/);
    expect(formatStarted("2026-12-08T09:12:00Z")).toMatch(/^Dec (7|8|9), \d{2}:\d{2}$/);
    expect(formatClock("nonsense")).toBe("");
    expect(formatStarted("nonsense")).toBe("");
  });
});
