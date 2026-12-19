import * as Primitive from "@radix-ui/react-dialog";
import { useState, type ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  /** The buttons, on the light bar at the foot of the dialog. */
  footer?: ReactNode;
  /** No padding around the body, for a dialog whose body fills it (the command palette). */
  flush?: boolean;
  className?: string;
}

/** A modal dialog: focus moves in, stays in, and returns to what opened it; Escape closes it (SDD 13.6). */
export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  flush = false,
  className,
}: DialogProps) {
  // Radix returns focus only to its own Trigger. Dialogs here are opened from ordinary buttons, so remember what had
  // focus when the dialog opened (render runs before focus moves in) and give it back on close.
  const [opener, setOpener] = useState<Element | null>(null);
  if (open && opener === null) setOpener(document.activeElement);
  return (
    <Primitive.Root open={open} onOpenChange={onOpenChange}>
      <Primitive.Portal>
        <Primitive.Overlay className="fixed inset-0 bg-backdrop/85" />
        <Primitive.Content
          {...(description === undefined ? { "aria-describedby": undefined } : {})}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            if (opener instanceof HTMLElement) opener.focus();
            setOpener(null);
          }}
          className={cn(
            "fixed top-1/2 left-1/2 flex max-h-[calc(100dvh-2rem)] w-[min(32rem,92vw)] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-dialog border border-line bg-surface",
            className,
          )}
        >
          <div className={cn("shrink-0 px-6 pt-6", flush && "px-0 pt-0")}>
            <Primitive.Title className={cn("font-display text-title font-semibold", flush && "sr-only")}>
              {title}
            </Primitive.Title>
            {description === undefined ? null : (
              <Primitive.Description className="mt-1 text-body text-quiet">{description}</Primitive.Description>
            )}
          </div>
          <div className={cn("min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-6", flush && "p-0")}>{children}</div>
          {footer === undefined ? null : (
            <div data-dialog-footer className="flex shrink-0 justify-end gap-2 border-t border-line bg-hover px-6 py-4">
              {footer}
            </div>
          )}
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  );
}
