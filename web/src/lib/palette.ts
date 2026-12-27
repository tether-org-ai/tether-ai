import type { Suggestion } from "./suggestions";

export type PaletteItem =
  | { kind: "filter"; id: string; label: string; suggestion: Suggestion }
  | { kind: "screen"; id: string; label: string; to: ScreenPath }
  | { kind: "session"; id: string; label: string; detail: string; sessionKey: string }
  | { kind: "search"; id: string; label: string; q: string }
  | { kind: "action"; id: string; label: string; action: "sign-out" };

/** The screens the palette can go to, in the order the navigation rail has them. */
export const SCREENS = [
  { to: "/", label: "Sessions" },
  { to: "/search", label: "Search" },
  { to: "/skills", label: "Skills" },
  { to: "/mcp", label: "MCP servers" },
  { to: "/accounts", label: "Accounts" },
  { to: "/history", label: "History" },
  { to: "/settings", label: "Settings" },
  { to: "/welcome", label: "Welcome" },
] as const;

/** What the palette can do without going to a screen: the account menu's other entry. */
export const ACTIONS = [{ action: "sign-out", label: "Sign out" }] as const;

export type ScreenPath = (typeof SCREENS)[number]["to"];

export interface FoundSession {
  key: string;
  title: string | null;
  detail: string;
}

/**
 * What the palette lists for what was typed: the values of a filter being typed, the screens that match, then the
 * sessions found, then a last line that searches everything for the text. With nothing typed it lists the screens
 * alone. The filters' names are left out: "account" goes to the Accounts screen.
 */
export function buildItems(
  text: string,
  sessions: readonly FoundSession[],
  suggestions: readonly Suggestion[] = [],
): PaletteItem[] {
  const typed = text.trim();
  const needle = typed.toLowerCase();
  const screens = SCREENS.filter((screen) => screen.label.toLowerCase().includes(needle)).map(
    (screen): PaletteItem => ({ kind: "screen", id: `screen:${screen.to}`, label: screen.label, to: screen.to }),
  );
  const actions = ACTIONS.filter((entry) => entry.label.toLowerCase().includes(needle)).map((entry): PaletteItem => ({
    kind: "action",
    id: `action:${entry.action}`,
    label: entry.label,
    action: entry.action,
  }));
  if (typed === "") return [...screens, ...actions];
  return [
    ...suggestions
      .filter((suggestion) => suggestion.done)
      .map((suggestion): PaletteItem => ({
        kind: "filter",
        id: `filter:${suggestion.id}`,
        label: suggestion.label,
        suggestion,
      })),
    ...screens,
    ...actions,
    ...sessions.map((session): PaletteItem => ({
      kind: "session",
      id: `session:${session.key}`,
      label: session.title ?? "Untitled session",
      detail: session.detail,
      sessionKey: session.key,
    })),
    { kind: "search", id: "search", label: `Search all sessions for “${typed}”`, q: typed },
  ];
}
