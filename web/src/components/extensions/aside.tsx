import { useNavigate } from "@tanstack/react-router";
import { X } from "lucide-react";
import { useEffect, type ReactNode } from "react";

import { cn } from "../../lib/cn";

/**
 * The panel beside a matrix that shows the row picked, with a close button. Escape closes it too, unless something
 * else (a dialog, a menu) already took the key.
 */
export function Aside({
  label,
  closeTo,
  className,
  children,
}: {
  label: string;
  /** Where closing goes: the matrix with nothing picked. */
  closeTo: "/skills" | "/mcp";
  className?: string;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape" && !event.defaultPrevented) void navigate({ to: closeTo });
    }
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [closeTo, navigate]);
  return (
    <aside
      aria-label={label}
      className={cn(
        "relative box-content flex min-w-0 flex-col gap-4 rounded-panel border border-line bg-surface p-5",
        className,
      )}
    >
      <button
        type="button"
        aria-label="Close"
        onClick={() => {
          void navigate({ to: closeTo });
        }}
        className="absolute top-3 right-3 grid size-7 place-items-center rounded-control text-quiet hover:bg-hover hover:text-ink"
      >
        <X aria-hidden="true" className="size-4" />
      </button>
      {children}
    </aside>
  );
}
