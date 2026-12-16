export type PaletteItem =
  | { kind: "screen"; id: string; label: string; to: ScreenPath }
  | { kind: "session"; id: string; label: string; detail: string; sessionKey: string }
  | { kind: "search"; id: string; label: string; q: string };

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

export type ScreenPath = (typeof SCREENS)[number]["to"];

export interface FoundSession {
  key: string;
  title: string | null;
  detail: string;
}

/**
 * What the palette lists for what was typed: the screens that match, then the sessions found, then a last line that
 * searches everything for the text. With nothing typed it lists the screens alone.
 */
export function buildItems(text: string, sessions: readonly FoundSession[]): PaletteItem[] {
  const typed = text.trim();
  const needle = typed.toLowerCase();
  const screens = SCREENS.filter((screen) => screen.label.toLowerCase().includes(needle)).map(
    (screen): PaletteItem => ({ kind: "screen", id: `screen:${screen.to}`, label: screen.label, to: screen.to }),
  );
  if (typed === "") return screens;
  return [
    ...screens,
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
