const NUMBER = new Intl.NumberFormat("en");
const DAY = new Intl.DateTimeFormat("en", { year: "numeric", month: "short", day: "numeric" });
const MOMENT = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });
const DAY_SHORT = new Intl.DateTimeFormat("en", { month: "short", day: "numeric" });
const CLOCK = new Intl.DateTimeFormat("en", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const STARTED = new Intl.DateTimeFormat("en", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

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

/**
 * The short way a table says when: "12 min ago", "2 hours ago", "Yesterday", "3 days ago", "2 weeks ago"; after a month
 * the day. `relativeTime` is the longer form, for prose.
 */
export function relativeShort(iso: string, now = Date.now()): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const seconds = Math.round((now - then) / 1_000);
  if (seconds < 45) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${String(Math.max(1, minutes))} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${String(hours)} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return "Yesterday";
  if (days < 7) return `${String(days)} days ago`;
  if (days < 30) {
    const weeks = Math.floor(days / 7);
    return `${String(weeks)} week${weeks === 1 ? "" : "s"} ago`;
  }
  return DAY.format(then);
}

/** A token count as the design writes it: 850, 88k, 1.2M. Nothing when the count is not known. */
export function formatTokens(tokens: number | null): string {
  if (tokens === null) return "";
  if (tokens < 1_000) return String(tokens);
  if (tokens < 999_500) return `${String(Math.round(tokens / 1_000))}k`;
  return `${(tokens / 1_000_000).toFixed(1)}M`;
}

/** A profile id without its agent: "claude:~/.claude-work" is "~/.claude-work". */
export function folderOf(profileId: string): string {
  return profileId.replace(/^[a-z-]+:/, "");
}

/** A folder with the home folder written as `~`, on any system: `/home/me/code/api` is `~/code/api`. */
export function shortPath(cwd: string | null): string {
  if (cwd === null) return "";
  return cwd.replace(/^\/(?:home|Users)\/[^/]+(?=\/|$)/, "~").replace(/^[A-Za-z]:\\Users\\[^\\]+(?=\\|$)/, "~");
}

/** The full local date and time, for a tooltip. */
export function formatMoment(iso: string): string {
  const then = new Date(iso);
  return Number.isNaN(then.getTime()) ? "" : MOMENT.format(then);
}

/** The time of day as the design writes it in a message's label: `09:12`. */
export function formatClock(iso: string): string {
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : CLOCK.format(at);
}

/** When something began, as the viewer's facts line writes it: `Dec 8, 09:12`. */
export function formatStarted(iso: string): string {
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : STARTED.format(at);
}

/** A day as `Nov 27`, and `Nov 27, 2025` when it is not this year. */
export function formatDay(iso: string, now = Date.now()): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  return at.getFullYear() === new Date(now).getFullYear() ? DAY_SHORT.format(at) : DAY.format(at);
}

/** A day as a result's facts line writes it: `today`, `yesterday`, then `Nov 27` or `Nov 27, 2025`. */
export function dayLabel(iso: string, now = Date.now()): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const today = new Date(now);
  const days = Math.round(
    (new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime() -
      new Date(at.getFullYear(), at.getMonth(), at.getDate()).getTime()) /
      86_400_000,
  );
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  return formatDay(iso, now);
}

/** The last folder of a path, either kind of separator: `/home/me/tether` is `tether`. */
export function projectName(cwd: string | null): string {
  if (cwd === null) return "";
  const parts = cwd.split(/[\\/]+/).filter((part) => part !== "");
  return parts[parts.length - 1] ?? cwd;
}
