import { useQuery } from "@tanstack/react-query";
import { Link, useLinkProps, useRouterState } from "@tanstack/react-router";
import { PanelLeft } from "lucide-react";
import type { ComponentType, ReactNode } from "react";

import { agentName } from "../../lib/agents";
import { systemStatusQuery } from "../../lib/auth";
import { relativeTime } from "../../lib/format";
import { cn } from "../../lib/cn";
import { facetsQuery } from "../../lib/sessions";
import { useSidebarHidden } from "../../lib/sidebar";
import mark from "../../assets/tether-mark-on-dark.svg";
import { AgentMark } from "../agent-mark";
import { AccountsIcon, HistoryIcon, McpIcon, SearchIcon, SessionsIcon, SkillsIcon, type IconProps } from "./icons";

/** The search icon is 16 px with a heavier stroke in the top bar and 18 px in the rail, like the others. */
function RailSearchIcon(props: IconProps) {
  return <SearchIcon size={18} strokeWidth={1.8} {...props} />;
}

/** The screens in the rail, in the design's order. Settings is not here: it is in the account menu. */
const NAV: readonly {
  to: "/" | "/search" | "/skills" | "/mcp" | "/accounts" | "/history";
  label: string;
  icon: ComponentType<IconProps>;
  /** Not finished yet, and read-only: the rail says so. */
  beta?: boolean;
}[] = [
  { to: "/", label: "Sessions", icon: SessionsIcon },
  { to: "/search", label: "Search", icon: RailSearchIcon },
  { to: "/skills", label: "Skills", icon: SkillsIcon, beta: true },
  { to: "/mcp", label: "MCP servers", icon: McpIcon, beta: true },
  { to: "/accounts", label: "Accounts", icon: AccountsIcon },
  { to: "/history", label: "History", icon: HistoryIcon },
];

/**
 * A rail link that says "you are here" for the whole screen, not just its exact address. The router would call
 * Sessions current everywhere (every address starts with `/`), so the answer is computed here and overrides its own.
 */
function RailLink({
  to,
  on,
  className,
  children,
}: {
  to: (typeof NAV)[number]["to"];
  on: boolean;
  className: string;
  children: ReactNode;
}) {
  const props = useLinkProps({ to, activeOptions: { exact: true } });
  return (
    <a {...props} aria-current={on ? "page" : undefined} data-status={on ? "active" : "inactive"} className={className}>
      {children}
    </a>
  );
}

/** A screen is on when you are on it or inside it: a session is inside Sessions, a skill inside Skills. */
function isOn(to: string, path: string): boolean {
  if (to === "/") return path === "/" || path.startsWith("/sessions");
  return path === to || path.startsWith(`${to}/`);
}

/** The dark side rail. It can be hidden, which leaves a narrow strip with the button that brings it back. */
export function Rail() {
  const [hidden, toggle] = useSidebarHidden();
  const label = hidden ? "Show sidebar" : "Hide sidebar";
  return (
    <nav
      aria-label="Main"
      className={cn(
        "flex shrink-0 flex-col gap-7 overflow-y-auto bg-night py-5 text-rail-bright",
        hidden ? "w-11 px-1.5" : "w-[220.66px] px-[14px]",
      )}
    >
      <div className="flex items-center justify-between">
        {!hidden && (
          <Link to="/" aria-label="Tether.ai home" className="flex items-center gap-[10px] px-2 py-0.5 text-white">
            <img src={mark} alt="" width={40} height={40} className="-m-1 block flex-none" />
            <span className="font-display text-[20px] font-semibold">tether.ai</span>
          </Link>
        )}
        {/* The same button in both states, so it keeps the focus when it is pressed. */}
        <button
          type="button"
          aria-label={label}
          title={label}
          onClick={toggle}
          className="flex size-8 flex-none items-center justify-center rounded-control text-rail-text hover:bg-rail-active/60 hover:text-white"
        >
          <PanelLeft size={18} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </div>
      {!hidden && <RailContent />}
    </nav>
  );
}

/** The six screens, the agents with how many sessions each has, and the index's state. */
function RailContent() {
  const path = useRouterState({ select: (state) => state.location.pathname });
  const facets = useQuery(facetsQuery);
  const status = useQuery(systemStatusQuery);
  const agents = (facets.data?.agents ?? []).filter((agent) => agent.count > 0);
  const index = status.data?.index;
  const lastChange = index?.last_change ?? null;
  return (
    <>
      <div className="flex flex-col gap-0.5">
        {NAV.map(({ to, label, icon: Icon, beta }) => {
          const on = isOn(to, path);
          return (
            <RailLink
              key={to}
              to={to}
              on={on}
              className={cn(
                "flex items-center gap-[10px] rounded-control px-[10px] py-[9px]",
                on ? "bg-rail-active font-medium text-white" : "text-rail-text hover:bg-rail-active/60",
              )}
            >
              <Icon />
              {label}
              {beta === true && (
                <>
                  {" "}
                  <span className="ml-auto rounded-[10px] border border-rail-quiet px-1.5 text-[11px] text-rail-bright">
                    Beta
                  </span>
                </>
              )}
            </RailLink>
          );
        })}
      </div>
      {agents.length > 0 && (
        <div className="flex flex-col gap-0.5">
          <div className="px-[10px] pb-1.5 text-[12px] text-rail-quiet">Agents</div>
          <ul aria-label="Agents" className="flex flex-col gap-0.5">
            {agents.map((agent) => (
              <li key={agent.value}>
                <Link
                  to="/"
                  search={{ agent: [agent.value], account: [], project: [], model: [], sort: "updated", order: "desc" }}
                  className="flex items-center gap-[10px] rounded-control px-[10px] py-[7px] text-[13px] text-rail-text hover:bg-rail-active/60"
                >
                  <AgentMark agent={agent.value} on="dark" className="rounded-[3px]" />
                  <span className="flex-1">{agentName(agent.value)}</span>
                  <span className="text-rail-quiet">{agent.count}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-auto px-[10px] text-label text-rail-quiet">
        <div>
          {index?.scan?.running === true
            ? "Indexing…"
            : (index?.scan?.error ?? null) === null
              ? "Index up to date"
              : "Index not up to date"}
        </div>
        {lastChange !== null && <div>Last change {relativeTime(lastChange)}</div>}
      </div>
    </>
  );
}
