import { infiniteQueryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap } from "./problem";

export type SearchResponse = components["schemas"]["SearchResponse"];
export type SearchResult = components["schemas"]["SearchResult"];
export type ParsedQuery = components["schemas"]["ParsedQuery"];

export const SEARCH_PAGE = 50;
export const MAX_QUERY = 500;

/** Results of a search, a page at a time. Keys start with `search`, so index events refresh them. */
export function searchQuery(q: string) {
  return infiniteQueryOptions({
    queryKey: ["search", q],
    enabled: q.trim() !== "",
    initialPageParam: 0,
    queryFn: async ({ pageParam, signal }) =>
      unwrap(await api.GET("/api/search", { params: { query: { q, limit: SEARCH_PAGE, offset: pageParam } }, signal })),
    getNextPageParam: (_last, pages) => {
      const shown = pages.reduce((sum, page) => sum + page.results.length, 0);
      const total = pages[0]?.total ?? 0;
      return shown < total ? shown : undefined;
    },
  });
}

/** One filter of the query: `agent:codex`. Its `key` and `value` rebuild the query without it. */
export interface Filter {
  key: "agent" | "account" | "project" | "after" | "role";
  value: string;
}

export function filtersOf(query: ParsedQuery): Filter[] {
  return [
    ...query.agents.map((value): Filter => ({ key: "agent", value })),
    ...query.accounts.map((value): Filter => ({ key: "account", value })),
    ...query.projects.map((value): Filter => ({ key: "project", value })),
    ...(query.after === null ? [] : [{ key: "after", value: query.after } satisfies Filter]),
    ...query.roles.map((value): Filter => ({ key: "role", value })),
  ];
}

/** The query text for the words and filters of a parsed query. The inverse of what the server read. */
export function buildQuery(query: ParsedQuery, without?: Filter): string {
  const words = query.terms.map((term) => (term.phrase ? `"${term.text}"` : term.text));
  const kept = filtersOf(query).filter((f) => f.key !== without?.key || f.value !== without.value);
  const filters = kept.map((f) => (/\s/.test(f.value) ? `${f.key}:"${f.value}"` : `${f.key}:${f.value}`));
  return [...words, ...filters].join(" ");
}
