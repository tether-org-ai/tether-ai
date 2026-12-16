import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, Outlet, useRouter } from "@tanstack/react-router";
import { History, List, Plug, Search, Settings, Sparkles, Users } from "lucide-react";
import { useEffect, useState } from "react";

import { signOut, systemStatusQuery } from "../../lib/auth";
import { useEventStream } from "../../lib/events";
import { useToast } from "../ui/use-toast";
import { describeError } from "../../lib/problem";
import { Badge } from "../ui/badge";
import mark from "../../tether-mark.svg";
import { AccountMenu } from "./account-menu";
import { CommandPalette } from "./command-palette";
import { GlobalSearch } from "./global-search";
import { Alerts } from "./alerts";

/** The screens in the rail, in order. A phase that adds a screen adds a line here. */
const NAV = [
  { to: "/", label: "Sessions", icon: List },
  { to: "/search", label: "Search", icon: Search },
  { to: "/skills", label: "Skills", icon: Sparkles },
  { to: "/mcp", label: "MCP servers", icon: Plug },
  { to: "/accounts", label: "Accounts", icon: Users },
  { to: "/history", label: "History", icon: History },
  { to: "/settings", label: "Settings", icon: Settings },
] as const;

/** The frame of every signed-in screen: navigation rail, top bar, alerts, and the screen itself (SDD 13.2). */
export function Shell({ username }: { username: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const toast = useToast();
  const status = useQuery(systemStatusQuery);
  const events = useEventStream(queryClient);
  const [palette, setPalette] = useState(false);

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
  }

  return (
    <div className="flex h-full">
      <nav
        aria-label="Main"
        className="flex w-14 shrink-0 flex-col gap-1 border-r border-border bg-surface p-2 md:w-48"
      >
        <Link to="/" className="mb-3 flex items-center gap-2 px-1 py-1" aria-label="Tether.ai home">
          <img src={mark} alt="" width={28} height={28} />
          <span className="hidden text-base font-semibold md:inline">Tether.ai</span>
        </Link>
        {NAV.map(({ to, label, icon: Icon }) => (
          <Link
            key={to}
            to={to}
            activeOptions={{ exact: true, includeSearch: false }}
            className="flex items-center gap-2 rounded-md px-2 py-2 text-sm text-muted hover:bg-surface-2 data-[status=active]:bg-accent-soft data-[status=active]:text-text"
          >
            <Icon aria-hidden="true" className="size-4 shrink-0" />
            <span className="sr-only md:not-sr-only">{label}</span>
          </Link>
        ))}
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center justify-end gap-3 border-b border-border bg-surface px-4">
          <GlobalSearch
            onOpenPalette={() => {
              setPalette(true);
            }}
          />
          {status.data?.read_only === true && <Badge tone="warn">Read-only</Badge>}
          <AccountMenu
            username={username}
            onSignOut={() => {
              void leave();
            }}
          />
        </header>
        <CommandPalette open={palette} onOpenChange={setPalette} />
        <Alerts warnings={status.data?.warnings ?? []} unreachable={status.isError} eventsLost={events === "lost"} />
        <main className="min-h-0 flex-1 overflow-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
