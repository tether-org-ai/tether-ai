import { THEMES, setTheme, useTheme } from "../../lib/theme";

/** System, Light or Dark. It applies at once, and only to this browser. */
export function ThemeChoice() {
  const theme = useTheme();
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h2 id="theme-heading" className="text-section font-semibold">
          Theme
        </h2>
        <p className="mt-1 text-meta text-quiet">
          System follows your computer&apos;s setting. The choice is kept in this browser.
        </p>
      </div>
      <div role="radiogroup" aria-labelledby="theme-heading" className="flex flex-wrap gap-5">
        {THEMES.map(({ value, label }) => (
          <label key={value} className="flex items-center gap-2">
            <input
              type="radio"
              name="theme"
              value={value}
              checked={theme === value}
              onChange={() => {
                setTheme(value);
              }}
              className="size-4 accent-ink"
            />
            {label}
          </label>
        ))}
      </div>
    </div>
  );
}
