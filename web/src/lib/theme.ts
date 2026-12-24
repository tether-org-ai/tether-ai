import { useSyncExternalStore } from "react";

/** "system" follows the operating system, also when it changes while the page is open. */
export type Theme = "system" | "light" | "dark";

export const THEMES: readonly { value: Theme; label: string }[] = [
  { value: "system", label: "System" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];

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
