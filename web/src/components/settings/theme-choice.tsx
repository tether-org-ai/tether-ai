import { cn } from "../../lib/cn";
import { setTheme, THEME_OFF, THEME_ON, THEME_OPTION, THEME_ROW, THEMES, useTheme } from "../../lib/theme";

/** Light, Dark or System, as a row of icons. It applies at once, and only to this browser. */
export function ThemeChoice() {
  const theme = useTheme();
  return (
    <div className="flex flex-col items-start gap-3">
      <div>
        <h2 id="theme-heading" className="text-section font-semibold">
          Theme
        </h2>
        <p className="mt-1 text-meta text-quiet">
          System follows your computer&apos;s setting. The choice is kept in this browser.
        </p>
      </div>
      <div role="radiogroup" aria-labelledby="theme-heading" className={THEME_ROW}>
        {THEMES.map(({ value, label, Icon }) => (
          <label
            key={value}
            title={label}
            className={cn(
              THEME_OPTION,
              "relative has-focus-visible:outline-2 has-focus-visible:outline-focus",
              theme === value ? THEME_ON : THEME_OFF,
            )}
          >
            <input
              type="radio"
              name="theme"
              value={value}
              aria-label={label}
              checked={theme === value}
              onChange={() => {
                setTheme(value);
              }}
              className="sr-only"
            />
            <Icon aria-hidden="true" className="size-4" />
          </label>
        ))}
      </div>
    </div>
  );
}
