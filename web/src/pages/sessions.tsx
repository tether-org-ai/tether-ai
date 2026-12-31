import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useCallback, useState } from "react";

import { FilterChips } from "../components/sessions/filter-chips";
import { OpenPackageButton, PackageDropZone } from "../components/sessions/open-package-button";
import { SelectionBar } from "../components/sessions/selection-bar";
import { SessionsTable } from "../components/sessions/sessions-table";
import { Page } from "../components/shell/page";
import { Button } from "../components/ui/button";
import { Panel } from "../components/ui/panel";
import { Spinner } from "../components/ui/spinner";
import { systemStatusQuery } from "../lib/auth";
import { MOST_AT_ONCE } from "../lib/batches";
import { formatCount } from "../lib/format";
import { describeError } from "../lib/problem";
import {
  activeFilterCount,
  facetsQuery,
  facetsQueryFor,
  inUseQuery,
  sessionsQuery,
  type SessionSearch,
} from "../lib/sessions";

interface SessionsProps {
  search: SessionSearch;
  onSearch: (next: SessionSearch) => void;
}

const plural = (n: number, one: string, many: string) => `${formatCount(n)} ${n === 1 ? one : many}`;

/** `/`: every session in the index, filtered and sorted by what the address says (SDD 13.2). */
export function Sessions({ search, onSearch }: SessionsProps) {
  const sessions = useInfiniteQuery(sessionsQuery(search));
  const facets = useQuery(facetsQuery);
  const fitting = useQuery(facetsQueryFor(search));
  const status = useQuery(systemStatusQuery);
  const inUse = useQuery(inUseQuery);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = sessions;
  const loadMore = useCallback(() => {
    if (hasNextPage && !isFetchingNextPage) void fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  const rows = sessions.data?.pages.flatMap((page) => page.items) ?? [];
  const total = sessions.data?.pages[0]?.total ?? 0;
  // What is ticked counts only while it is in the list: a change never touches a session the person cannot see.
  const [ticked, setTicked] = useState<ReadonlySet<string> | null>(null);
  const chosen = ticked === null ? [] : rows.filter((row) => ticked.has(row.key));
  const chosenKeys = new Set(chosen.map((row) => row.key));
  const canWrite = status.data?.writes_enabled === true && !status.data.read_only;
  const selection =
    ticked === null
      ? undefined
      : {
          keys: chosenKeys,
          full: chosen.length >= MOST_AT_ONCE,
          toggle: (key: string) => {
            const next = new Set(chosenKeys);
            if (!next.delete(key)) next.add(key);
            setTicked(next);
          },
          toggleAll: () => {
            setTicked(new Set(chosen.length > 0 ? [] : rows.slice(0, MOST_AT_ONCE).map((row) => row.key)));
          },
        };
  const filtered = activeFilterCount(search) > 0;
  const index = status.data?.index;
  const subtitle =
    index === undefined || facets.data === undefined
      ? undefined
      : `${plural(index.sessions, "conversation", "conversations")} from ${plural(facets.data.agents.length, "agent", "agents")} and ${plural(index.profiles, "profile", "profiles")} on this computer`;

  return (
    <PackageDropZone>
      <Page
        title="Sessions"
        subtitle={subtitle}
        width={1240}
        actions={
          <>
            <OpenPackageButton />
            <Button
              variant={ticked === null ? "primary" : "secondary"}
              disabled={rows.length === 0 && ticked === null}
              onClick={() => {
                setTicked(ticked === null ? new Set() : null);
              }}
            >
              {ticked === null ? "Select sessions" : "Stop selecting"}
            </Button>
          </>
        }
      >
        <FilterChips search={search} facets={fitting.data} everything={facets.data} onChange={onSearch} />
        {ticked !== null && (
          <SelectionBar
            chosen={chosen}
            onClear={() => {
              setTicked(new Set());
            }}
            disabledReason={canWrite ? undefined : "Changing sessions is switched off on this server"}
          />
        )}
        <div aria-busy={sessions.isPlaceholderData} className={sessions.isPlaceholderData ? "opacity-60" : undefined}>
          {sessions.isPending && <Spinner label="Loading sessions" />}
          {sessions.isError && (
            <Panel role="alert" className="flex flex-col items-start gap-2 p-6 text-danger">
              <p>{describeError(sessions.error)}</p>
              <Button
                onClick={() => {
                  void sessions.refetch();
                }}
              >
                Try again
              </Button>
            </Panel>
          )}
          {sessions.isSuccess && rows.length === 0 && (
            <Panel className="p-6 text-quiet">
              {filtered ? "No session matches these filters." : "No sessions have been found yet."}
            </Panel>
          )}
          {sessions.isSuccess && rows.length > 0 && (
            <div className="flex flex-col gap-5 overflow-x-auto">
              <SessionsTable
                rows={rows}
                inUse={inUse.data}
                total={total}
                sort={search.sort}
                order={search.order}
                onSort={(sort, order) => {
                  onSearch({ ...search, sort, order });
                }}
                onNearEnd={loadMore}
                loadingMore={isFetchingNextPage}
                selection={selection}
              />
              <p role="status" className="text-[13px] text-quiet">
                Showing {formatCount(rows.length)} of {formatCount(total)}.{hasNextPage ? " Scroll to load more." : ""}
              </p>
            </div>
          )}
        </div>
      </Page>
    </PackageDropZone>
  );
}
