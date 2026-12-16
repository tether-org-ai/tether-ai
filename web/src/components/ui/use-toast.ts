import { createContext, useContext } from "react";

export type Tone = "info" | "error";

export interface Toasts {
  show: (text: string, tone?: Tone) => void;
}

export const ToastContext = createContext<Toasts | null>(null);

export function useToast(): Toasts {
  const toasts = useContext(ToastContext);
  if (toasts === null) throw new Error("useToast needs a ToastProvider above it.");
  return toasts;
}
