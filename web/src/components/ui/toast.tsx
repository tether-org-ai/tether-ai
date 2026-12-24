import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";

import { cn } from "../../lib/cn";
import { ToastContext, type ToastAction, type Tone } from "./use-toast";

interface ToastItem {
  id: number;
  tone: Tone;
  text: string;
  action?: ToastAction;
}

const LIFETIME_MS = 6_000;
/** A toast with a button stays 5 seconds: the only time a change can be undone in the app (SDD 13.4). */
const ACTION_LIFETIME_MS = 5_000;

/** Short messages that fade after a few seconds. They sit in a polite live region, so they are read out too. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const next = useRef(1);
  const dismiss = useCallback((id: number) => {
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);
  const show = useCallback(
    (text: string, tone: Tone = "info", action?: ToastAction) => {
      const id = next.current++;
      setItems((current) => [...current, { id, tone, text, ...(action === undefined ? {} : { action }) }]);
      setTimeout(
        () => {
          dismiss(id);
        },
        action === undefined ? LIFETIME_MS : ACTION_LIFETIME_MS,
      );
    },
    [dismiss],
  );
  const value = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div role="status" aria-live="polite" className="fixed right-4 bottom-4 z-50 flex flex-col gap-2">
        {items.map((item) => (
          <div
            key={item.id}
            className={cn(
              "flex items-center gap-3 rounded-button px-4 py-3 text-body text-on-ink",
              item.tone === "error" ? "bg-danger" : "bg-ink",
            )}
          >
            {item.action === undefined ? (
              item.text
            ) : (
              <>
                <span>{item.text}</span>
                <button
                  type="button"
                  className="rounded-button border border-current/40 px-2.5 py-1 font-medium hover:bg-current/10"
                  onClick={() => {
                    item.action?.onClick();
                    dismiss(item.id);
                  }}
                >
                  {item.action.label}
                </button>
              </>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
