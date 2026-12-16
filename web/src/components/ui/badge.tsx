import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

/** `ok` and `warn` are the old names of `success` and `caution`. */
type Tone = "neutral" | "success" | "caution" | "danger" | "ok" | "warn";

const tones: Record<Tone, string> = {
  neutral: "bg-rule text-body-2",
  success: "bg-success-bg text-success-fg",
  caution: "bg-caution-bg text-caution-fg",
  danger: "bg-danger-bg text-danger-fg",
  ok: "bg-success-bg text-success-fg",
  warn: "bg-caution-bg text-caution-fg",
};

/**
 * A small label. The text always says what it means: colour is never the only signal. `tag` is the quieter form for
 * what kind of thing something is (Desktop, CLI), not what state it is in.
 */
export function Badge({
  tone = "neutral",
  tag = false,
  children,
}: {
  tone?: Tone;
  tag?: boolean;
  children: ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center",
        tag
          ? "rounded-[4px] border border-control-edge bg-chip px-1.5 py-px text-[11.5px] text-body-2"
          : cn("rounded-[10px] px-2 py-px text-label", tones[tone]),
      )}
    >
      {children}
    </span>
  );
}
