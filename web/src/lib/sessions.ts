import { infiniteQueryOptions, keepPreviousData, queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap } from "./problem";

export type SessionSummary = components["schemas"]["SessionSummary"];
export type SessionDetail = components["schemas"]["SessionDetail"];

export const SORTS = ["updated", "created", "messages", "size", "title"] as const;
export type Sort = (typeof SORTS)[number];
export type Order = "asc" | "desc";

/** What the sessions screen keeps in the address, so a view can be bookmarked and shared (SDD 13.5). */
export interface SessionSearch {
  agent: string[];
  account: string[];
  project: string[];
  model: string[];
  after?: string;
  before?: string;
  /** Only sessions added from a package someone shared (FR-SHR-06). */
  shared?: true;
  sort: Sort;
  order: Order;
}

export const DEFAULT_SORT: { sort: Sort; order: Order } = { sort: "updated", order: "desc" };

const DAY = /^\d{4}-\d{2}-\d{2}$/;

function strings(value: unknown): string[] {
  const list = Array.isArray(value) ? (value as unknown[]) : value === undefined ? [] : [value];
  return [...new Set(list.filter((item): item is string => typeof item === "string" && item !== ""))];
}

function day(value: unknown): string | undefined {
  return typeof value === "string" && DAY.test(value) && !Number.isNaN(Date.parse(value)) ? value : undefined;
}

/** Make the address's search params into filters. Anything unreadable falls back to the default: a bad link still opens. */
export function parseSessionSearch(raw: Record<string, unknown>): SessionSearch {
  const sort = SORTS.find((candidate) => candidate === raw.sort) ?? DEFAULT_SORT.sort;
  const after = day(raw.after);
  const before = day(raw.before);
  return {
    agent: strings(raw.agent),
    account: strings(raw.account),
    project: strings(raw.project),
    model: strings(raw.model),
    ...(after === undefined ? {} : { after }),
    ...(before === undefined ? {} : { before }),
    ...(raw.shared === true || raw.shared === "true" ? { shared: true as const } : {}),
    sort,
    order: raw.order === "asc" || raw.order === "desc" ? raw.order : sort === "title" ? "asc" : DEFAULT_SORT.order,
  };
}

/** The periods the date chip offers, in days back from today. */
export const RANGE_PRESETS = [7, 30, 90] as const;

/** The day, in UTC, that many days before `now`, as the API takes it: `2026-11-16`. */
export function daysAgo(days: number, now = Date.now()): string {
  return new Date(now - days * 86_400_000).toISOString().slice(0, 10);
}

const DAY_FULL = new Intl.DateTimeFormat("en", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
const DAY_SHORT = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" });

/** What the date chip says: a preset by its name ("Last 30 days"), else the dates, else "Any time". */
export function rangeLabel(search: SessionSearch, now = Date.now()): string {
  const { after, before } = search;
  if (after === undefined && before === undefined) return "Any time";
  const full = (day: string) => DAY_FULL.format(Date.parse(day));
  if (before === undefined && after !== undefined) {
    const preset = RANGE_PRESETS.find((days) => daysAgo(days, now) === after);
    return preset === undefined ? `From ${full(after)}` : `Last ${String(preset)} days`;
  }
  if (after === undefined && before !== undefined) return `Until ${full(before)}`;
  if (after !== undefined && before !== undefined) {
    const sameYear = after.slice(0, 4) === before.slice(0, 4);
    return `${sameYear ? DAY_SHORT.format(Date.parse(after)) : full(after)} – ${full(before)}`;
  }
  return "Any time";
}

/** How many filters are on, counting each value and each end of the date range. */
export function activeFilterCount(search: SessionSearch): number {
  return (
    search.agent.length +
    search.account.length +
    search.project.length +
    search.model.length +
    (search.after === undefined ? 0 : 1) +
    (search.before === undefined ? 0 : 1) +
    (search.shared === true ? 1 : 0)
  );
}

export const PAGE_SIZE = 100;

/** The filters alone, without the sort: what the list and the values each filter offers are asked with. */
function filtersOf({ agent, account, project, model, after, before, shared }: SessionSearch) {
  return { agent, account, project, model, after, before, shared };
}

/** Sessions, a page at a time by cursor. Query keys start with `sessions`, so index events refresh them. */
export function sessionsQuery(search: SessionSearch) {
  return infiniteQueryOptions({
    queryKey: ["sessions", "list", search],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam, signal }) =>
      unwrap(
        await api.GET("/api/sessions", {
          params: {
            query: {
              ...filtersOf(search),
              sort: search.sort,
              order: search.order,
              cursor: pageParam,
              limit: PAGE_SIZE,
            },
          },
          signal,
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    // A new filter or sort keeps showing the old rows, dimmed, until the new ones arrive: no flash of an empty page.
    placeholderData: keepPreviousData,
  });
}

/** What each filter can be, given the other filters that are on. */
export function facetsQueryFor(search: SessionSearch) {
  const query = filtersOf(search);
  return queryOptions({
    queryKey: ["sessions", "facets", query],
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/sessions/facets", { params: { query }, signal })),
    staleTime: 30_000,
    // The menu you are ticking values in stays as it is until the new counts arrive.
    placeholderData: keepPreviousData,
  });
}

/** What each filter can be when none is on: everything on this computer. */
export const facetsQuery = facetsQueryFor(parseSessionSearch({}));

/**
 * The keys of the sessions whose file changed in the last 20 seconds. Asked for every 5 seconds while the page is in
 * view: a session stops being in use without anything happening, so no event says so.
 */
export const inUseQuery = queryOptions({
  queryKey: ["sessions", "in-use"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/sessions/in-use", { signal })),
  select: (body) => new Set(body.keys),
  refetchInterval: 5_000,
});
