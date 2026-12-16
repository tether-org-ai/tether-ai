import { describe, expect, it } from "vitest";

import { formatBytes, formatCount, formatMoment, projectName, relativeTime } from "./format";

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
