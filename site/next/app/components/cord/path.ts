// The cord's geometry, apart from the DOM.
import type { LogoId } from "../../content/agents";

export type Point = { x: number; y: number };
/** A point on the cord and how far along it lies. */
export type Sample = Point & { s: number };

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

/**
 * The curves of buildCordPath as a table of points, so that scrolling needs no calls into the DOM (reading a point
 * off an SVG path costs a fraction of a millisecond each time).
 */
export function sampleCord(points: Point[], perCurve = 100): Sample[] {
  const [first, ...rest] = points;
  if (!first || rest.length === 0) return [];
  const samples: Sample[] = [{ s: 0, x: first.x, y: first.y }];
  let previous = first;
  for (const point of rest) {
    const middle = (point.y - previous.y) / 2;
    for (let i = 1; i <= perCurve; i++) {
      const t = i / perCurve;
      const u = 1 - t;
      const [a, b, c, d] = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t];
      const x = (a + b) * previous.x + (c + d) * point.x;
      const y = a * previous.y + b * (previous.y + middle) + c * (point.y - middle) + d * point.y;
      const last = samples[samples.length - 1]!;
      samples.push({ s: last.s + Math.hypot(x - last.x, y - last.y), x, y });
    }
    previous = point;
  }
  return samples;
}

/** The point of the cord at the given height, clamped to its ends. Works because the cord only goes down. */
export function atHeight(samples: Sample[], y: number): Sample {
  let low = 0;
  let high = samples.length - 1;
  if (y <= samples[low]!.y) return samples[low]!;
  if (y >= samples[high]!.y) return samples[high]!;
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (samples[middle]!.y < y) low = middle;
    else high = middle;
  }
  const a = samples[low]!;
  const b = samples[high]!;
  const share = (y - a.y) / (b.y - a.y || 1);
  return { s: a.s + (b.s - a.s) * share, x: a.x + (b.x - a.x) * share, y };
}

export const AGENT_SEQUENCE: readonly LogoId[] = ["claude", "codex", "cursor", "opencode", "antigravity", "copilot", "claude"];

export function logoAfter(passed: number): LogoId {
  return AGENT_SEQUENCE[Math.max(0, Math.min(passed, AGENT_SEQUENCE.length - 1))]!;
}

export function stationsPassed(stationYs: number[], dotY: number): number {
  return stationYs.filter((y) => y <= dotY + 2).length;
}
