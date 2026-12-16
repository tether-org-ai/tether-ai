import * as Menu from "@radix-ui/react-dropdown-menu";
import { LogOut, User } from "lucide-react";
import { useState } from "react";

import { Button } from "../ui/button";

/** The signed-in username, with Sign out. Radix gives it the menu roles and arrow-key navigation. */
export function AccountMenu({ username, onSignOut }: { username: string; onSignOut: () => void }) {
  // The menu is drawn inside the top bar rather than at the end of the page, so it stays inside a landmark.
  const [host, setHost] = useState<HTMLSpanElement | null>(null);
  return (
    <span ref={setHost}>
      <Menu.Root>
        <Menu.Trigger asChild>
          <Button variant="ghost" aria-label={`Account menu, signed in as ${username}`}>
            <User aria-hidden="true" className="size-4" />
            <span className="max-w-32 truncate">{username}</span>
          </Button>
        </Menu.Trigger>
        <Menu.Portal container={host}>
          <Menu.Content
            align="end"
            sideOffset={4}
            className="min-w-44 rounded-md border border-border bg-surface p-1 shadow-lg"
          >
            <Menu.Label className="px-2 py-1 text-xs text-muted">Signed in as {username}</Menu.Label>
            <Menu.Item
              onSelect={onSignOut}
              className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-sm outline-none data-[highlighted]:bg-surface-2"
            >
              <LogOut aria-hidden="true" className="size-4" />
              Sign out
            </Menu.Item>
          </Menu.Content>
        </Menu.Portal>
      </Menu.Root>
    </span>
  );
}
