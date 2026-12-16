import { useContext, type ReactNode } from "react";

import { cn } from "../../lib/cn";
import { AlertsSlot } from "./alerts-slot";

/** The widest a screen's content gets in the design, in px, by screen. */
export type PageWidth = 1180 | 1240 | 1300 | 1320;

/**
 * The frame of a screen's content: the shell's alerts, then the 34 px title with its subtitle on the left and the
 * screen's buttons on the right, then the screen. Paddings and widths are the design's (28/32/40; per-screen maximum).
 */
export function Page({
  title,
  subtitle,
  actions,
  width,
  loose = false,
  children,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  width: PageWidth;
  /** The accounts screen spaces its parts 22 px apart, the others 20. */
  loose?: boolean;
  children: ReactNode;
}) {
  const alerts = useContext(AlertsSlot);
  return (
    <div
      data-page
      className={cn("flex w-full flex-col px-8 pt-7 pb-10", loose ? "gap-[22px]" : "gap-5")}
      style={{ maxWidth: width }}
    >
      {alerts}
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-[320px] flex-1">
          <h1 className="font-display text-page-title font-semibold">{title}</h1>
          {subtitle === undefined ? null : <p className="mt-1 leading-[18px] text-quiet">{subtitle}</p>}
        </div>
        {actions}
      </div>
      {children}
    </div>
  );
}
