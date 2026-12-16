import type { ComponentProps } from "react";

import { cn } from "../../lib/cn";

/** `ghost` is the old name of `quiet`; screens still on it move over as each is rebuilt. */
type Variant = "primary" | "secondary" | "danger" | "quiet" | "on-dark" | "ghost";
type Size = "md" | "viewer" | "sm" | "xs";

const variants: Record<Variant, string> = {
  primary: "border-ink bg-ink text-white font-medium hover:bg-rail-active",
  secondary: "border-control-edge bg-surface text-ink font-medium hover:bg-hover",
  danger: "border-control-edge bg-surface text-danger font-medium hover:bg-hover",
  quiet: "border-transparent bg-transparent text-quiet font-medium hover:bg-hover hover:text-ink",
  ghost: "border-transparent bg-transparent text-ink font-medium hover:bg-hover",
  "on-dark": "border-transparent bg-surface text-ink font-semibold hover:bg-rail-bright",
};

// Heights of the design: 40 on pages, 38 in the viewer's header, 36 and 30 inside panels.
const sizes: Record<Size, string> = {
  md: "h-10 px-4",
  viewer: "h-[38px] px-[14px]",
  sm: "h-9 px-[14px]",
  xs: "h-[30px] px-[10px] text-meta",
};

export const RELEASE_TWO = "Comes in release 2";

export interface ButtonProps extends ComponentProps<"button"> {
  variant?: Variant;
  size?: Size;
  /** Shows a busy state and ignores clicks, so a form cannot be sent twice. */
  busy?: boolean;
  /** A control the design draws that this release does not do yet: shown as the design has it, disabled, with a tip. */
  releaseTwo?: boolean;
}

export function Button({
  variant = "secondary",
  size = "md",
  busy = false,
  releaseTwo = false,
  className,
  disabled,
  title,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      title={releaseTwo ? RELEASE_TWO : title}
      disabled={disabled === true || busy || releaseTwo}
      aria-busy={busy || undefined}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-button border text-body whitespace-nowrap transition-colors",
        "disabled:cursor-not-allowed disabled:opacity-60",
        sizes[size],
        variants[variant],
        className,
      )}
    >
      {children}
    </button>
  );
}
