const NUMBER = new Intl.NumberFormat("en");
const DAY = new Intl.DateTimeFormat("en", { year: "numeric", month: "short", day: "numeric" });
const MOMENT = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

export function formatCount(n: number): string {
  return NUMBER.format(n);
}

/** 1,234 bytes as `1.2 KB`. Sizes are powers of 1024, as file managers show them. */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${String(bytes)} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value >= 10 ? String(Math.round(value)) : value.toFixed(1)} ${units[unit] ?? "TB"}`;
}

/** "5 minutes ago", up to a month; after that the day. `now` is a parameter so tests do not depend on the clock. */
export function relativeTime(iso: string, now = Date.now()): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const seconds = Math.round((now - then) / 1_000);
  if (seconds < 45) return "just now";
  const steps: [number, string][] = [
    [3_600, "minute"],
    [86_400, "hour"],
    [30 * 86_400, "day"],
  ];
  const sizes = [60, 3_600, 86_400];
  for (const [index, [limit, unit]] of steps.entries()) {
    if (seconds < limit) {
      const n = Math.max(1, Math.round(seconds / (sizes[index] ?? 1)));
      return `${String(n)} ${unit}${n === 1 ? "" : "s"} ago`;
    }
  }
  return DAY.format(then);
}

/** The full local date and time, for a tooltip. */
export function formatMoment(iso: string): string {
  const then = new Date(iso);
  return Number.isNaN(then.getTime()) ? "" : MOMENT.format(then);
}

/** The last folder of a path, either kind of separator: `/home/me/tether` is `tether`. */
export function projectName(cwd: string | null): string {
  if (cwd === null) return "";
  const parts = cwd.split(/[\\/]+/).filter((part) => part !== "");
  return parts[parts.length - 1] ?? cwd;
}
