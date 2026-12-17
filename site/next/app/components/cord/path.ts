// The cord's geometry, apart from the DOM.
import type { LogoId } from "../../content/agents";

export type Point = { x: number; y: number };
export type PathLike = { getTotalLength(): number; getPointAtLength(s: number): Point };

/** One curve per pair of points, leaving and arriving straight down, so the cord never doubles back. */
export function buildCordPath(points: Point[]): string {
  const [first, ...rest] = points;
  if (!first || rest.length === 0) return "";
  const n = (value: number) => value.toFixed(1);
  let previous = first;
  let d = `M${n(first.x)} ${n(first.y)}`;
  for (const point of rest) {
    const middle = (point.y - previous.y) / 2;
    d += ` C${n(previous.x)} ${n(previous.y + middle)} ${n(point.x)} ${n(point.y - middle)} ${n(point.x)} ${n(point.y)}`;
    previous = point;
  }
  return d;
}

/** How far along the path the given height is. Works because the path only goes down. */
export function lengthAtHeight(path: PathLike, y: number): number {
  let low = 0;
  let high = path.getTotalLength();
  if (y >= path.getPointAtLength(high).y) return high;
  if (y <= path.getPointAtLength(0).y) return 0;
  for (let i = 0; i < 24; i++) {
    const middle = (low + high) / 2;
    if (path.getPointAtLength(middle).y < y) low = middle;
    else high = middle;
  }
  return low;
}

export const AGENT_SEQUENCE: readonly LogoId[] = ["claude", "codex", "cursor", "opencode", "antigravity", "copilot", "claude"];

export function logoAfter(passed: number): LogoId {
  return AGENT_SEQUENCE[Math.max(0, Math.min(passed, AGENT_SEQUENCE.length - 1))]!;
}

export function stationsPassed(stationYs: number[], dotY: number): number {
  return stationYs.filter((y) => y <= dotY + 2).length;
}
