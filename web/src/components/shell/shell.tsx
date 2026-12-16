import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Outlet, useRouter, useRouterState } from "@tanstack/react-router";
import { useEffect, useState } from "react";

import { signOut, systemStatusQuery } from "../../lib/auth";
import { useEventStream } from "../../lib/events";
import { useToast } from "../ui/use-toast";
import { describeError } from "../../lib/problem";
import { Badge } from "../ui/badge";
import { AccountMenu } from "./account-menu";
import { CommandPalette } from "./command-palette";
import { GlobalSearch } from "./global-search";
import { Alerts } from "./alerts";
import { AlertsSlot } from "./alerts-slot";
import { Rail } from "./rail";

/** The frame of every signed-in screen: navigation rail, top bar, alerts, and the screen itself (SDD 13.2). */
export function Shell({ username }: { username: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const toast = useToast();
  const status = useQuery(systemStatusQuery);
  const events = useEventStream(queryClient);
  const [palette, setPalette] = useState(false);
  // Only the sessions list is drawn with the search bar and account menu above it. Every other board starts with its
  // own header (a session, the search screen) or with its title, so the bar steps aside there; Ctrl K still opens the
  // palette, which also holds Settings and Sign out.
  const ownHeader = useRouterState({
    select: ({ location }) => {
      const path = location.pathname;
      return (
        path.startsWith("/sessions/") ||
        ["/search", "/skills", "/mcp", "/accounts", "/history"].some(
          (screen) => path === screen || path.startsWith(`${screen}/`),
        )
      );
    },
  });

  // Ctrl K (⌘ K on a Mac) opens the palette from anywhere, also while typing in a box.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette((open) => !open);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  async function leave() {
    try {
      await signOut();
    } catch (error) {
      toast.show(describeError(error), "error");
      return;
    }
    // What was loaded belongs to the person who just left: none of it stays in memory for the next sign-in.
    queryClient.clear();
    await router.navigate({ to: "/login" });
    // Screens still on the page while it was being left may have asked again: none of that stays either.
    queryClient.clear();
  }

  return (
    <div className="flex h-full">
      <Rail />
      <div className="flex min-w-0 flex-1 flex-col">
        {!ownHeader && (
          <header className="flex shrink-0 flex-wrap items-center gap-3 border-b border-line bg-surface px-8 py-[14px]">
            <GlobalSearch
              onOpenPalette={() => {
                setPalette(true);
              }}
            />
            {status.data?.read_only === true && <Badge tone="caution">Read-only</Badge>}
            <AccountMenu
              username={username}
              onSignOut={() => {
                void leave();
              }}
            />
          </header>
        )}
        <CommandPalette
          open={palette}
          onOpenChange={setPalette}
          onSignOut={() => {
            void leave();
          }}
        />
        <main className="min-h-0 flex-1 overflow-auto">
          <AlertsSlot.Provider
            value={
              <Alerts
                warnings={status.data?.warnings ?? []}
                unreachable={status.isError}
                eventsLost={events === "lost"}
              />
            }
          >
            <Outlet />
          </AlertsSlot.Provider>
        </main>
      </div>
    </div>
  );
}
