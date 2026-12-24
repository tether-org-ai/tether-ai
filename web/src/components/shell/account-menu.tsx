import * as Menu from "@radix-ui/react-dropdown-menu";
import { Link } from "@tanstack/react-router";
import { LogOut, Settings, User } from "lucide-react";
import { type KeyboardEvent, useState } from "react";

import { cn } from "../../lib/cn";
import { setTheme, THEME_OFF, THEME_ON, THEME_OPTION, THEME_ROW, THEMES, useTheme } from "../../lib/theme";
import { Button } from "../ui/button";

const ITEM =
  "flex cursor-pointer items-center gap-2 rounded-control px-2 py-1.5 text-body outline-none data-[highlighted]:bg-hover";

/** The themes are side by side, and Radix only moves through a menu with up and down: this adds left and right. */
function moveSideways(event: KeyboardEvent<HTMLElement>) {
  const item = event.target as HTMLElement;
  const next =
    event.key === "ArrowRight"
      ? item.nextElementSibling
      : event.key === "ArrowLeft"
        ? item.previousElementSibling
        : null;
  if (next instanceof HTMLElement) next.focus();
}

/** The signed-in username, with the theme, Settings and Sign out. Radix gives it the menu roles and arrow-key navigation. */
export function AccountMenu({ username, onSignOut }: { username: string; onSignOut: () => void }) {
  // The menu is drawn inside the top bar rather than at the end of the page, so it stays inside a landmark.
  const theme = useTheme();
  const [host, setHost] = useState<HTMLSpanElement | null>(null);
  return (
    <span ref={setHost} className="ml-auto">
      <Menu.Root>
        <Menu.Trigger asChild>
          <Button variant="quiet" size="sm" aria-label={`Account menu, signed in as ${username}`}>
            <User aria-hidden="true" className="size-4" />
            <span className="max-w-32 truncate">{username}</span>
          </Button>
        </Menu.Trigger>
        <Menu.Portal container={host}>
          <Menu.Content
            align="end"
            sideOffset={4}
            className="z-10 min-w-44 rounded-panel border border-line bg-surface p-1"
          >
            <Menu.Label className="px-2 py-1 text-label text-quiet">Signed in as {username}</Menu.Label>
            <div className="my-1 flex items-center justify-between gap-4 border-y border-line px-2 py-1.5">
              <span aria-hidden="true" className="text-label text-quiet">
                Theme
              </span>
              <Menu.RadioGroup value={theme} aria-label="Theme" className={THEME_ROW} onKeyDown={moveSideways}>
                {THEMES.map(({ value, label, Icon }) => (
                  <Menu.RadioItem
                    key={value}
                    value={value}
                    textValue={label}
                    aria-label={label}
                    title={label}
                    className={cn(THEME_OPTION, theme === value ? THEME_ON : THEME_OFF)}
                    onSelect={(event) => {
                      event.preventDefault(); // The menu stays open: you see the theme and can try another.
                      setTheme(value);
                    }}
                  >
                    <Icon aria-hidden="true" className="size-4" />
                  </Menu.RadioItem>
                ))}
              </Menu.RadioGroup>
            </div>
            <Menu.Item asChild>
              <Link to="/settings" className={ITEM}>
                <Settings aria-hidden="true" className="size-4" />
                Settings
              </Link>
            </Menu.Item>
            <Menu.Item onSelect={onSignOut} className={ITEM}>
              <LogOut aria-hidden="true" className="size-4" />
              Sign out
            </Menu.Item>
          </Menu.Content>
        </Menu.Portal>
      </Menu.Root>
    </span>
  );
}
