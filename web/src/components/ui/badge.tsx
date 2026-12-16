import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

type Tone = "neutral" | "ok" | "warn" | "danger";

const tones: Record<Tone, string> = {
  neutral: "bg-surface-2 text-muted",
  ok: "bg-surface-2 text-ok",
  warn: "bg-surface-2 text-warn",
  danger: "bg-surface-2 text-danger",
};

/** A small label. The text always says what it means: colour is never the only signal. */
export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={cn("inline-flex items-center rounded px-1.5 py-0.5 text-xs font-medium", tones[tone])}>
      {children}
    </span>
  );
}
