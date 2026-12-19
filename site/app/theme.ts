export type Theme = "light" | "dark";
/** What the visitor chose. "system" (the default, and what is kept when nothing was chosen) follows the operating system, live. */
export type Preference = Theme | "system";
export const THEME_KEY = "tether-theme";

/** Runs in the page head before the first paint, so the page never flashes the other theme. Keep it small and self-contained. */
export const PRE_PAINT = `(function(){try{var s=localStorage.getItem("${THEME_KEY}");var d=s?s==="dark":matchMedia("(prefers-color-scheme: dark)").matches;document.documentElement.dataset.theme=d?"dark":"light"}catch(e){}})()`;

export function storedPreference(): Preference {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    return stored === "light" || stored === "dark" ? stored : "system";
  } catch {
    return "system";
  }
}

export function systemTheme(): Theme {
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** Shows the theme a preference means right now, and returns it. */
export function applyPreference(preference: Preference): Theme {
  const theme = preference === "system" ? systemTheme() : preference;
  document.documentElement.dataset.theme = theme;
  return theme;
}

/** Applies a preference and remembers it. Choosing System forgets any pinned theme. */
export function choosePreference(preference: Preference): void {
  try {
    if (preference === "system") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, preference);
  } catch {
    // Storage can be blocked; the choice then lasts until the page is closed.
  }
  applyPreference(preference);
}

/**
 * The theme button: shows the other theme than the one on screen. A theme the system does not have is remembered; the
 * theme the system has is not, so the page goes back to following the system.
 */
export function toggleTheme(): Theme {
  const target: Theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  choosePreference(target === systemTheme() ? "system" : target);
  return target;
}
