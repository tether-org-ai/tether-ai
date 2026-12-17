import { describe, expect, it } from "vitest";
import { AGENT_SEQUENCE, buildCordPath, lengthAtHeight, logoAfter, stationsPassed } from "../app/components/cord/path";

/** A straight drop of the given length, standing in for an SVG path. */
const drop = (length: number) => ({
  getTotalLength: () => length,
  getPointAtLength: (s: number) => ({ x: 0, y: s }),
});

describe("cord geometry", () => {
  it("joins two points with a curve whose ends run straight down", () => {
    expect(buildCordPath([{ x: 0, y: 0 }, { x: 100, y: 200 }])).toBe("M0.0 0.0 C0.0 100.0 100.0 100.0 100.0 200.0");
  });

  it("chains one curve per pair", () => {
    expect(buildCordPath([{ x: 0, y: 0 }, { x: 10, y: 10 }, { x: 0, y: 30 }]).match(/C/g)).toHaveLength(2);
  });

  it("draws nothing for fewer than two points", () => {
    expect(buildCordPath([])).toBe("");
    expect(buildCordPath([{ x: 1, y: 1 }])).toBe("");
  });

  it("finds how far along the cord a height is, within its ends", () => {
    expect(lengthAtHeight(drop(1000), 550)).toBeCloseTo(550, 1);
    expect(lengthAtHeight(drop(1000), -5)).toBe(0);
    expect(lengthAtHeight(drop(1000), 5000)).toBe(1000);
  });

  it("changes the logo at each station and ends on Claude", () => {
    expect(AGENT_SEQUENCE).toEqual(["claude", "codex", "cursor", "opencode", "antigravity", "copilot", "claude"]);
    expect([logoAfter(0), logoAfter(2), logoAfter(6), logoAfter(9)]).toEqual(["claude", "cursor", "claude", "claude"]);
  });

  it("counts the stations the dot has passed", () => {
    expect(stationsPassed([100, 300, 500], 301)).toBe(2);
    expect(stationsPassed([100, 300, 500], 0)).toBe(0);
  });
});
