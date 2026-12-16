import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { WarningIcon } from "../shell/icons";

type Tone = "caution" | "success" | "danger";

const tones: Record<Tone, string> = {
  caution: "border-caution-line bg-caution-bg text-caution-fg",
  success: "border-success-bg bg-success-bg text-success-fg",
  danger: "border-danger-bg bg-danger-bg text-danger-fg",
};

/** A line that says something about the state of things: a warning, a result. It is read out when it appears. */
export function Banner({
  tone,
  icon = <WarningIcon />,
  action,
  className,
  children,
}: {
  tone: Tone;
  icon?: ReactNode;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      role="status"
      className={cn("flex flex-wrap items-center gap-3 rounded-button border px-4 py-3", tones[tone], className)}
    >
      {icon}
      <span className="min-w-[300px] flex-1">{children}</span>
      {action}
    </div>
  );
}
