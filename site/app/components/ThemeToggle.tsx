import { useEffect, useState } from "react";
import { useMessages } from "../i18n";
import { applyPreference, storedPreference, THEME_KEY, toggleTheme, type Theme } from "../theme";

const icon = (children: React.ReactNode, className: string) => (
  <svg className={className} width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {children}
  </svg>
);

/**
 * One button for light and dark. Until it is clicked the page follows the operating system, live; a click shows the other
 * theme and remembers it, and a click that lands on the system's own theme goes back to following it. Both icons are in
 * the page and the theme picks one, so the icon is right before the page is live.
 */
export function ThemeToggle() {
  const m = useMessages();
  const [theme, setTheme] = useState<Theme>("light");

  useEffect(() => {
    // Read the choice again now that the page is live: the system may have changed while it was loading.
    setTheme(applyPreference(storedPreference()));
    const query = matchMedia("(prefers-color-scheme: dark)");
    const followSystem = () => {
      if (storedPreference() === "system") setTheme(applyPreference("system"));
    };
    // Another tab changed the choice.
    const otherTab = (event: StorageEvent) => {
      if (event.key === THEME_KEY || event.key === null) setTheme(applyPreference(storedPreference()));
    };
    query.addEventListener("change", followSystem);
    window.addEventListener("storage", otherTab);
    return () => {
      query.removeEventListener("change", followSystem);
      window.removeEventListener("storage", otherTab);
    };
  }, []);

  const label = theme === "dark" ? m.theme.toLight : m.theme.toDark;
  return (
    <button
      type="button"
      data-theme-toggle
      aria-label={label}
      title={label}
      onClick={() => setTheme(toggleTheme())}
      className="flex size-10 items-center justify-center rounded-[10px] border border-track bg-surface text-ink"
    >
      {icon(<path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z" />, "theme-light")}
      {icon(
        <>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4" />
        </>,
        "theme-dark",
      )}
    </button>
  );
}
