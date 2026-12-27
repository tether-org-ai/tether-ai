import { queryOptions, useQuery } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap } from "./problem";
import { filterText, type Filter } from "./search";
import { daysAgo, RANGE_PRESETS } from "./sessions";

export type FilterChoices = components["schemas"]["FilterChoices"];

/** The filters of the search box, and what each one narrows by. */
const FILTERS = [
  { key: "agent", about: "One agent, such as Claude or Codex" },
  { key: "account", about: "One account, by its e-mail or name" },
  { key: "project", about: "One project folder" },
  { key: "after", about: "Last active on or after a day" },
  { key: "role", about: "Who said it: you, the agent or a tool" },
] as const satisfies readonly { key: Filter["key"]; about: string }[];

const ROLES = [
  { value: "user", name: "What you said" },
  { value: "assistant", name: "What the agent said" },
  { value: "tool", name: "Tool output" },
];

/** From how many letters on a word may be the start of a filter: one letter would open the list at every other word. */
const NAME_FROM = 2;

/** One line of the list under the search box. */
export interface Suggestion {
  id: string;
  label: string;
  /** What else it is known as, or what it does. */
  detail?: string;
  /** The sessions it finds. */
  count?: number;
  /** The agent whose mark goes before it. */
  agent?: string;
  /** What takes the place of the piece being typed. */
  insert: string;
  /** A whole filter, ready to search with. `agent:` alone is not: its value comes next. */
  done: boolean;
}

/** The piece of the query the caret is in. */
export interface Token {
  start: number;
  end: number;
  /** The filter it is, or null for a plain word. */
  key: Filter["key"] | null;
  /** The text up to the caret: of the value for a filter, without its quotes, else of the word. */
  typed: string;
}

const isSpace = (char: string) => /\s/.test(char);

/** After the quote that closes the one at `open`, or the end of the text when nothing closes it. */
function afterQuote(text: string, open: number): number {
  const close = text.indexOf('"', open + 1);
  return close === -1 ? text.length : close + 1;
}

/**
 * The piece of the query the caret is in or right after, cut as the server cuts it (`_split` in index/query.py). Null
 * between two pieces and inside an "exact phrase", where a colon means nothing.
 */
export function tokenAt(text: string, position: number): Token | null {
  // The text can change under the caret (a filter unticked, the palette closed), and leave it past the end.
  const caret = Math.min(position, text.length);
  let at = 0;
  while (at < caret) {
    if (isSpace(text.charAt(at))) {
      at += 1;
      continue;
    }
    const start = at;
    if (text.charAt(start) === '"') {
      at = afterQuote(text, start);
      if (caret <= at) return null;
      continue;
    }
    while (at < text.length && !isSpace(text.charAt(at))) {
      if (text.charAt(at) === '"' && text.charAt(at - 1) === ":") {
        at = afterQuote(text, at);
        break;
      }
      at += 1;
    }
    if (caret <= at) return readToken(text, start, at, caret);
  }
  return null;
}

function readToken(text: string, start: number, end: number, caret: number): Token {
  const piece = text.slice(start, caret);
  const colon = piece.indexOf(":");
  const name = piece.slice(0, Math.max(colon, 0)).toLowerCase();
  const key = FILTERS.find((filter) => filter.key === name)?.key ?? null;
  if (key === null) return { start, end, key, typed: piece };
  return { start, end, key, typed: piece.slice(colon + 1).replace(/^"|"$/g, "") };
}

interface Choice {
  value: string;
  label?: string;
  name?: string | null;
  count?: number;
}

function choicesFor(key: Filter["key"], choices: FilterChoices | undefined, now: number): readonly Choice[] {
  switch (key) {
    case "agent":
      return choices?.agents ?? [];
    case "account":
      return choices?.accounts ?? [];
    case "project":
      return choices?.projects ?? [];
    case "role":
      return ROLES;
    case "after":
      return [0, ...RANGE_PRESETS].map((days) => {
        const day = daysAgo(days, now);
        return { value: day, label: days === 0 ? "Today" : `Last ${String(days)} days`, name: day };
      });
  }
}

/** The choices that have the typed text in them, the ones that start with it first. None when it is one, complete. */
function matching(choices: readonly Choice[], typed: string): Choice[] {
  const needle = typed.trim().toLowerCase();
  const texts = (choice: Choice) => [choice.value, choice.label, choice.name].map((text) => (text ?? "").toLowerCase());
  const found = choices.filter((choice) => texts(choice).some((text) => text.includes(needle)));
  if (found.length === 1 && found[0]?.value.toLowerCase() === needle) return [];
  const starts = (choice: Choice) => texts(choice).some((text) => text.startsWith(needle));
  return [...found.filter(starts), ...found.filter((choice) => !starts(choice))];
}

/** What to offer for the piece the caret is in: a filter's values, or the filters whose name is being typed. */
export function suggest(
  text: string,
  caret: number,
  choices: FilterChoices | undefined,
  now = Date.now(),
): { token: Token; items: Suggestion[] } {
  const empty = text.trim() === "";
  const token = (empty ? null : tokenAt(text, caret)) ?? {
    start: empty ? 0 : caret,
    end: empty ? text.length : caret,
    key: null,
    typed: "",
  };
  const { key } = token;
  if (key !== null) {
    const items = matching(choicesFor(key, choices, now), token.typed).map(({ value, label = value, name, count }) => ({
      id: `${key}:${value}`,
      label,
      ...(name && name.toLowerCase() !== label.toLowerCase() ? { detail: name } : {}),
      ...(count === undefined ? {} : { count }),
      ...(key === "agent" ? { agent: value } : {}),
      insert: filterText({ key, value }),
      done: true,
    }));
    return { token, items };
  }
  // The rest of the word counts too: with the caret back in `age|nt:codex` there is nothing to complete.
  const word = text.slice(token.start, token.end).toLowerCase();
  if (!empty && word.length < NAME_FROM) return { token, items: [] };
  const names = FILTERS.filter((filter) => empty || filter.key.startsWith(word));
  return {
    token,
    items: names.map((filter) => ({
      id: filter.key,
      label: `${filter.key}:`,
      detail: filter.about,
      insert: `${filter.key}:`,
      done: false,
    })),
  };
}

/** The query with the suggestion in place of the piece being typed, and where the caret goes. */
export function complete(text: string, token: Token, suggestion: Suggestion): { text: string; caret: number } {
  const before = text.slice(0, token.start);
  const after = text.slice(token.end);
  const inserted = suggestion.done ? `${suggestion.insert} ` : suggestion.insert;
  return {
    text: before + inserted + (suggestion.done ? after.trimStart() : after),
    caret: before.length + inserted.length,
  };
}

/** What each filter can be. The key starts with `search`, so index events refresh it. */
const filterChoicesQuery = queryOptions({
  queryKey: ["search", "filters"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/search/filters", { signal })),
  staleTime: 30_000,
});

/** `suggest` with the values of this index, asked for once a filter that needs them is being typed. */
export function useSuggestions(text: string, caret: number): { token: Token; items: Suggestion[] } {
  const key = tokenAt(text, caret)?.key;
  const choices = useQuery({
    ...filterChoicesQuery,
    enabled: key === "agent" || key === "account" || key === "project",
  });
  return suggest(text, caret, choices.data);
}
