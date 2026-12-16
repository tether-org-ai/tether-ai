import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useCallback } from "react";

import { FacetPanel } from "../components/sessions/facet-panel";
import { SessionsTable } from "../components/sessions/sessions-table";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { formatCount } from "../lib/format";
import { describeError } from "../lib/problem";
import { activeFilterCount, facetsQuery, SORTS, sessionsQuery, type SessionSearch, type Sort } from "../lib/sessions";

const SORT_LABEL: Record<Sort, string> = {
  updated: "Last active",
  created: "Created",
  messages: "Messages",
  size: "Size",
  title: "Title",
};

interface SessionsProps {
  search: SessionSearch;
  onSearch: (next: SessionSearch) => void;
}

/** `/`: every session in the index, filtered and sorted by what the address says (SDD 13.2). */
export function Sessions({ search, onSearch }: SessionsProps) {
  const sessions = useInfiniteQuery(sessionsQuery(search));
  const facets = useQuery(facetsQuery);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = sessions;
  const loadMore = useCallback(() => {
    if (hasNextPage && !isFetchingNextPage) void fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  const rows = sessions.data?.pages.flatMap((page) => page.items) ?? [];
  const total = sessions.data?.pages[0]?.total ?? 0;
  const filtered = activeFilterCount(search) > 0;

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Sessions</h1>
        <div className="flex items-center gap-3 text-sm">
          <span role="status" className="text-muted">
            {sessions.isSuccess && `${formatCount(total)} ${total === 1 ? "session" : "sessions"}`}
          </span>
          <label className="flex items-center gap-2">
            Sort by
            <select
              value={search.sort}
              onChange={(event) => {
                const sort = SORTS.find((candidate) => candidate === event.target.value) ?? search.sort;
                onSearch({ ...search, sort, order: sort === "title" ? "asc" : "desc" });
              }}
              className="rounded-md border border-border bg-surface px-2 py-1"
            >
              {SORTS.map((sort) => (
                <option key={sort} value={sort}>
                  {SORT_LABEL[sort]}
                </option>
              ))}
            </select>
          </label>
          <Button
            variant="ghost"
            onClick={() => {
              onSearch({ ...search, order: search.order === "asc" ? "desc" : "asc" });
            }}
          >
            {search.order === "asc" ? "Ascending" : "Descending"}
          </Button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-6 md:flex-row">
        <FacetPanel search={search} facets={facets.data} onChange={onSearch} />
        <div
          aria-busy={sessions.isPlaceholderData}
          className={`flex min-h-0 min-w-0 flex-1 flex-col overflow-x-auto ${sessions.isPlaceholderData ? "opacity-60" : ""}`}
        >
          {sessions.isPending && <Spinner label="Loading sessions" />}
          {sessions.isError && (
            <div role="alert" className="flex flex-col items-start gap-2 text-danger">
              <p>{describeError(sessions.error)}</p>
              <Button
                onClick={() => {
                  void sessions.refetch();
                }}
              >
                Try again
              </Button>
            </div>
          )}
          {sessions.isSuccess && rows.length === 0 && (
            <p className="text-muted">
              {filtered ? "No session matches these filters." : "No sessions have been found yet."}
            </p>
          )}
          {sessions.isSuccess && rows.length > 0 && (
            <SessionsTable
              rows={rows}
              total={total}
              sort={search.sort}
              order={search.order}
              onSort={(sort, order) => {
                onSearch({ ...search, sort, order });
              }}
              onNearEnd={loadMore}
              loadingMore={isFetchingNextPage}
            />
          )}
        </div>
      </div>
    </div>
  );
}
