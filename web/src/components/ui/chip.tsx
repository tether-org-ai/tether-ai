import type { ComponentProps } from "react";

import { cn } from "../../lib/cn";
import { ChevronDownIcon } from "../shell/icons";

/**
 * A 34 px pill. A plain chip is a toggle (`selected` says whether it is on); a `menu` chip opens a menu or a list, and
 * shows a chevron to say so (`chevron` turns that off or on by itself).
 */
export function Chip({
  selected = false,
  menu = false,
  chevron = menu,
  className,
  children,
  ...rest
}: ComponentProps<"button"> & { selected?: boolean; menu?: boolean; chevron?: boolean }) {
  return (
    <button
      type="button"
      {...(menu ? { "aria-haspopup": "menu" as const } : { "aria-pressed": selected })}
      {...rest}
      className={cn(
        "inline-flex h-[34px] items-center gap-1.5 rounded-full border px-3 text-meta whitespace-nowrap",
        "disabled:cursor-not-allowed disabled:opacity-60",
        selected ? "border-ink bg-ink text-on-ink" : "border-control-edge bg-surface text-ink hover:bg-hover",
        className,
      )}
    >
      {children}
      {chevron && <ChevronDownIcon />}
    </button>
  );
}
