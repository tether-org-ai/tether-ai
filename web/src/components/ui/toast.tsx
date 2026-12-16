import { useCallback, useMemo, useRef, useState, type ReactNode } from "react";

import { cn } from "../../lib/cn";
import { ToastContext, type Tone } from "./use-toast";

interface ToastItem {
  id: number;
  tone: Tone;
  text: string;
}

const LIFETIME_MS = 6_000;

/** Short messages that fade after a few seconds. They sit in a polite live region, so they are read out too. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const next = useRef(1);
  const show = useCallback((text: string, tone: Tone = "info") => {
    const id = next.current++;
    setItems((current) => [...current, { id, tone, text }]);
    setTimeout(() => {
      setItems((current) => current.filter((item) => item.id !== id));
    }, LIFETIME_MS);
  }, []);
  const value = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div role="status" aria-live="polite" className="fixed right-4 bottom-4 z-50 flex flex-col gap-2">
        {items.map((item) => (
          <div
            key={item.id}
            className={cn(
              "rounded-md border bg-surface px-3 py-2 text-sm shadow-lg",
              item.tone === "error" ? "border-danger text-danger" : "border-border",
            )}
          >
            {item.text}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
