import { createContext, useContext } from "react";

export type Tone = "info" | "error";

/** A button on a toast, such as "Undo". The toast stays longer, so there is time to press it. */
export interface ToastAction {
  label: string;
  onClick: () => void;
}

export interface Toasts {
  show: (text: string, tone?: Tone, action?: ToastAction) => void;
}

export const ToastContext = createContext<Toasts | null>(null);

export function useToast(): Toasts {
  const toasts = useContext(ToastContext);
  if (toasts === null) throw new Error("useToast needs a ToastProvider above it.");
  return toasts;
}
