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
    sort,
    order: raw.order === "asc" || raw.order === "desc" ? raw.order : sort === "title" ? "asc" : DEFAULT_SORT.order,
  };
}

/** How many filters are on, counting each value and each end of the date range. */
export function activeFilterCount(search: SessionSearch): number {
  return (
    search.agent.length +
    search.account.length +
    search.project.length +
    search.model.length +
    (search.after === undefined ? 0 : 1) +
    (search.before === undefined ? 0 : 1)
  );
}

export const PAGE_SIZE = 100;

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
              agent: search.agent,
              account: search.account,
              project: search.project,
              model: search.model,
              after: search.after,
              before: search.before,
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

export const facetsQuery = queryOptions({
  queryKey: ["sessions", "facets"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/sessions/facets", { signal })),
  staleTime: 30_000,
});
