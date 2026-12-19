import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { applyPreference, choosePreference, storedPreference, THEME_KEY, type Preference } from "../theme";

const icon = (children: ReactNode) => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {children}
  </svg>
);

const OPTIONS: { id: Preference; label: string; mark: ReactNode }[] = [
  { id: "system", label: "System", mark: icon(<><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /></>) },
  { id: "light", label: "Light", mark: icon(<><circle cx="12" cy="12" r="4" /><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4" /></>) },
  { id: "dark", label: "Dark", mark: icon(<path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z" />) },
];

/**
 * Chooses System, Light or Dark. System, the default, follows the operating system and changes with it while the page is
 * open. Light and Dark stay until the visitor goes back to System.
 */
export function ThemeToggle() {
  const [preference, setPreference] = useState<Preference>("system");
  const buttons = useRef<Record<string, HTMLButtonElement | null>>({});

  useEffect(() => {
    // Read the choice again now that the page is live: the system may have changed while it was loading.
    const initial = storedPreference();
    applyPreference(initial);
    setPreference(initial);
    const query = matchMedia("(prefers-color-scheme: dark)");
    const followSystem = () => {
      if (storedPreference() === "system") applyPreference("system");
    };
    // Another tab changed the choice.
    const otherTab = (event: StorageEvent) => {
      if (event.key !== THEME_KEY && event.key !== null) return;
      const next = storedPreference();
      applyPreference(next);
      setPreference(next);
    };
    query.addEventListener("change", followSystem);
    window.addEventListener("storage", otherTab);
    return () => {
      query.removeEventListener("change", followSystem);
      window.removeEventListener("storage", otherTab);
    };
  }, []);

  const choose = (next: Preference) => {
    choosePreference(next);
    setPreference(next);
  };

  const onKeyDown = (event: KeyboardEvent, index: number) => {
    const step = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : event.key === "ArrowLeft" || event.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = OPTIONS[(index + step + OPTIONS.length) % OPTIONS.length]!;
    choose(next.id);
    buttons.current[next.id]?.focus();
  };

  const current = OPTIONS.find((o) => o.id === preference)!;
  const next = OPTIONS[(OPTIONS.indexOf(current) + 1) % OPTIONS.length]!;

  return (
    <>
      {/* On narrow screens one button steps through System, Light and Dark, so the header keeps its room. */}
      <button
        type="button"
        data-theme-cycle
        aria-label={`Theme: ${current.label}. Switch to ${next.label}`}
        title={`Theme: ${current.label}`}
        onClick={() => choose(next.id)}
        className="flex size-10 items-center justify-center rounded-[10px] border border-track bg-surface text-ink lg:hidden"
      >
        {current.mark}
      </button>
      <div role="radiogroup" aria-label="Theme" className="hidden h-10 items-center gap-0.5 rounded-[10px] lg:flex border border-track bg-surface p-[3px]">
      {OPTIONS.map((option, index) => {
        const checked = preference === option.id;
        return (
          <button
            key={option.id}
            ref={(el) => {
              buttons.current[option.id] = el;
            }}
            type="button"
            role="radio"
            aria-checked={checked}
            aria-label={option.label}
            title={option.label}
            tabIndex={checked ? 0 : -1}
            onClick={() => choose(option.id)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={`flex size-[30px] items-center justify-center rounded-[7px] border-0 ${checked ? "bg-ink text-surface" : "bg-transparent text-quiet"}`}
          >
            {option.mark}
          </button>
        );
      })}
      </div>
    </>
  );
}
