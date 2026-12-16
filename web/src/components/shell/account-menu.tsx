import * as Menu from "@radix-ui/react-dropdown-menu";
import { Link } from "@tanstack/react-router";
import { LogOut, Settings, User } from "lucide-react";
import { useState } from "react";

import { Button } from "../ui/button";

const ITEM =
  "flex cursor-pointer items-center gap-2 rounded-control px-2 py-1.5 text-body outline-none data-[highlighted]:bg-hover";

/** The signed-in username, with Settings and Sign out. Radix gives it the menu roles and arrow-key navigation. */
export function AccountMenu({ username, onSignOut }: { username: string; onSignOut: () => void }) {
  // The menu is drawn inside the top bar rather than at the end of the page, so it stays inside a landmark.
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
