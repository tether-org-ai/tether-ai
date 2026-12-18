import { describe, expect, it } from "vitest";
import { AGENT_SEQUENCE, atHeight, buildCordPath, logoAfter, sampleCord, stationsPassed } from "../app/components/cord/path";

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

  it("samples the same curves, with distances along them", () => {
    const straight = sampleCord([{ x: 0, y: 0 }, { x: 0, y: 100 }, { x: 0, y: 300 }]);
    expect(straight[0]).toEqual({ s: 0, x: 0, y: 0 });
    expect(straight.at(-1)!.s).toBeCloseTo(300, 0);
    // Halfway through a swing, the curve is halfway across.
    expect(atHeight(sampleCord([{ x: 0, y: 0 }, { x: 100, y: 200 }]), 100).x).toBeCloseTo(50, 0);
  });

  it("finds the point at a height, within the cord's ends", () => {
    const samples = sampleCord([{ x: 0, y: 0 }, { x: 0, y: 1000 }]);
    expect(atHeight(samples, 550).s).toBeCloseTo(550, 0);
    expect(atHeight(samples, 550).y).toBeCloseTo(550, 6);
    expect(atHeight(samples, -5).s).toBe(0);
    expect(atHeight(samples, 5000).s).toBeCloseTo(1000, 0);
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
