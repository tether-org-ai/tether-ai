import { Link } from "@tanstack/react-router";
import { ArrowDown, ArrowUp } from "lucide-react";

import { agentName } from "../../lib/agents";
import { cn } from "../../lib/cn";
import { formatBytes, formatCount, formatMoment, projectName, relativeTime } from "../../lib/format";
import { DEFAULT_SORT, type Order, type SessionSummary, type Sort } from "../../lib/sessions";
import { AgentMark } from "../agent-mark";
import { Spinner } from "../ui/spinner";
import { VirtualRows } from "../ui/virtual-rows";

export const ROW_HEIGHT = 44;
const COLUMNS =
  "grid grid-cols-[minmax(12rem,3fr)_8rem_minmax(7rem,1.5fr)_minmax(8rem,2fr)_5.5rem_5rem_7.5rem] gap-3 px-3";

interface Column {
  label: string;
  sort?: Sort;
  align?: "right";
}

const HEADERS: Column[] = [
  { label: "Title", sort: "title" },
  { label: "Agent" },
  { label: "Project" },
  { label: "Account" },
  { label: "Messages", sort: "messages", align: "right" },
  { label: "Size", sort: "size", align: "right" },
  { label: "Updated", sort: "updated" },
];

interface SessionsTableProps {
  rows: readonly SessionSummary[];
  /** How many sessions match in all, loaded or not. */
  total: number;
  sort: Sort;
  order: Order;
  onSort: (sort: Sort, order: Order) => void;
  onNearEnd: () => void;
  loadingMore: boolean;
}

function accountOf(row: SessionSummary): string {
  return row.account_email ?? row.account_name ?? row.profile_label ?? "";
}

export function SessionsTable({ rows, total, sort, order, onSort, onNearEnd, loadingMore }: SessionsTableProps) {
  function sortBy(next: Sort) {
    if (next === sort) onSort(sort, order === "asc" ? "desc" : "asc");
    else onSort(next, next === "title" ? "asc" : DEFAULT_SORT.order);
  }

  return (
    <div
      role="table"
      aria-label="Sessions"
      aria-rowcount={total + 1}
      className="flex min-h-0 min-w-[56rem] flex-1 flex-col overflow-hidden rounded-lg border border-border bg-surface"
    >
      <div role="row" aria-rowindex={1} className={cn(COLUMNS, "border-b border-border bg-surface-2 py-2 text-xs")}>
        {HEADERS.map(({ label, sort: key, align }) => (
          <div
            key={label}
            role="columnheader"
            aria-sort={key === undefined || key !== sort ? undefined : order === "asc" ? "ascending" : "descending"}
            className={cn("font-semibold text-muted", align === "right" && "text-right")}
          >
            {key === undefined ? (
              label
            ) : (
              <button
                type="button"
                onClick={() => {
                  sortBy(key);
                }}
                className={cn(
                  "inline-flex items-center gap-1 rounded hover:text-text",
                  align === "right" && "flex-row-reverse",
                )}
              >
                {label}
                {key === sort &&
                  (order === "asc" ? (
                    <ArrowUp aria-hidden="true" className="size-3" />
                  ) : (
                    <ArrowDown aria-hidden="true" className="size-3" />
                  ))}
              </button>
            )}
          </div>
        ))}
      </div>
      <VirtualRows
        count={rows.length}
        rowHeight={ROW_HEIGHT}
        onNearEnd={onNearEnd}
        renderRow={(index) => {
          const row = rows[index];
          if (row === undefined) return null;
          return (
            <div
              role="row"
              aria-rowindex={index + 2}
              className={cn(COLUMNS, "h-full items-center border-b border-border text-sm hover:bg-surface-2")}
            >
              <div role="cell" className="min-w-0">
                <Link
                  to="/sessions/$key"
                  params={{ key: row.key }}
                  className="block truncate font-medium hover:underline"
                >
                  {row.title ?? "Untitled session"}
                </Link>
              </div>
              <div role="cell" className="flex min-w-0 items-center gap-2">
                <AgentMark agent={row.agent} />
                <span className="truncate">
                  {agentName(row.agent) === row.agent ? row.agent_name : agentName(row.agent)}
                </span>
              </div>
              <div role="cell" title={row.cwd ?? undefined} className="truncate text-muted">
                {projectName(row.cwd)}
              </div>
              <div role="cell" className="truncate text-muted">
                {accountOf(row)}
              </div>
              <div role="cell" className="text-right tabular-nums">
                {formatCount(row.message_count)}
              </div>
              <div role="cell" className="text-right text-muted tabular-nums">
                {formatBytes(row.size_bytes)}
              </div>
              <div role="cell" title={formatMoment(row.updated_at)} className="truncate text-muted">
                {relativeTime(row.updated_at)}
              </div>
            </div>
          );
        }}
      />
      {loadingMore && (
        <div className="border-t border-border px-3 py-2 text-sm text-muted">
          <Spinner label="Loading more sessions" />
        </div>
      )}
    </div>
  );
}
