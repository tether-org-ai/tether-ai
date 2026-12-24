import { type LucideIcon, Monitor, Moon, Sun } from "lucide-react";
import { useSyncExternalStore } from "react";

/** "system" follows the operating system, also when it changes while the page is open. */
export type Theme = "system" | "light" | "dark";

/** In the order they are shown. Only the icon is drawn: the label is its name on hover and for a screen reader. */
export const THEMES: readonly { value: Theme; label: string; Icon: LucideIcon }[] = [
  { value: "light", label: "Light", Icon: Sun },
  { value: "dark", label: "Dark", Icon: Moon },
  { value: "system", label: "System", Icon: Monitor },
];

/** The look of the switch, in Settings and in the account menu: a row of icons where the chosen one is filled. */
export const THEME_ROW = "inline-flex gap-0.5 rounded-button border border-control-edge bg-page p-0.5";
export const THEME_OPTION = "flex h-7 w-9 cursor-pointer items-center justify-center rounded-control";
export const THEME_ON = "bg-control-edge text-ink";
export const THEME_OFF = "text-quiet hover:text-ink";

const KEY = "tether.theme"; // public/theme.js reads it too, before the page is drawn
const listeners = new Set<() => void>();

/** The theme that was chosen is on the page itself (`<html data-theme>`), where the stylesheet looks for it. */
function currentTheme(): Theme {
  const chosen = document.documentElement.dataset.theme;
  return chosen === "light" || chosen === "dark" ? chosen : "system";
}

/** Shows a theme and remembers it in this browser. */
export function setTheme(theme: Theme): void {
  if (theme === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme;
  try {
    if (theme === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, theme);
  } catch {
    // The browser refuses storage: the choice lasts until the page is closed.
  }
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** The chosen theme, kept up to date wherever it is changed. */
export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, currentTheme);
}
