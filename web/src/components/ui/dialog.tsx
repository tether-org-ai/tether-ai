import * as Primitive from "@radix-ui/react-dialog";
import { useState, type ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  className?: string;
}

/** A modal dialog: focus moves in, stays in, and returns to what opened it; Escape closes it (SDD 13.6). */
export function Dialog({ open, onOpenChange, title, description, children, className }: DialogProps) {
  // Radix returns focus only to its own Trigger. Dialogs here are opened from ordinary buttons, so remember what had
  // focus when the dialog opened (render runs before focus moves in) and give it back on close.
  const [opener, setOpener] = useState<Element | null>(null);
  if (open && opener === null) setOpener(document.activeElement);
  return (
    <Primitive.Root open={open} onOpenChange={onOpenChange}>
      <Primitive.Portal>
        <Primitive.Overlay className="fixed inset-0 bg-black/50" />
        <Primitive.Content
          {...(description === undefined ? { "aria-describedby": undefined } : {})}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            if (opener instanceof HTMLElement) opener.focus();
            setOpener(null);
          }}
          className={cn(
            "fixed top-1/2 left-1/2 w-[min(32rem,92vw)] -translate-x-1/2 -translate-y-1/2 rounded-lg border border-border bg-surface p-5 shadow-xl",
            className,
          )}
        >
          <Primitive.Title className="text-base font-semibold">{title}</Primitive.Title>
          {description === undefined ? null : (
            <Primitive.Description className="mt-1 text-sm text-muted">{description}</Primitive.Description>
          )}
          <div className="mt-4">{children}</div>
        </Primitive.Content>
      </Primitive.Portal>
    </Primitive.Root>
  );
}
