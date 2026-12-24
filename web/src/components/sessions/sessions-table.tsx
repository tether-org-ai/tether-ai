import { Link } from "@tanstack/react-router";
import { ArrowDown, ArrowUp } from "lucide-react";

import { agentName } from "../../lib/agents";
import { cn } from "../../lib/cn";
import { formatMoment, formatTokens, projectName, relativeShort } from "../../lib/format";
import { DEFAULT_SORT, type Order, type SessionSummary, type Sort } from "../../lib/sessions";
import { AgentMark } from "../agent-mark";
import { Badge } from "../ui/badge";
import { Spinner } from "../ui/spinner";
import { VirtualRows } from "../ui/virtual-rows";
import { InUseTag } from "./in-use-tag";

/** A row is 62 px: two lines (the title and what the conversation began with), 12 px above and below, one rule. */
export const ROW_HEIGHT = 62;

// The widths the design's table settles on at 1440 px: Conversation takes 40%, Project the rest.
const COLUMNS = "grid grid-cols-[minmax(0,40%)_195px_137px_minmax(0,1fr)_70px_114px]";

interface Column {
  label: string;
  sort?: Sort;
  align?: "right";
}

const HEADERS: Column[] = [
  { label: "Conversation", sort: "title" },
  { label: "Agent" },
  { label: "Account" },
  { label: "Project" },
  { label: "Tokens", align: "right" },
  { label: "Updated", sort: "updated", align: "right" },
];

const SURFACE: Readonly<Record<string, string>> = { cli: "CLI", desktop: "Desktop", vscode: "VS Code" };

interface SessionsTableProps {
  rows: readonly SessionSummary[];
  /** The sessions in use now, by key. Until it is known, each row says what was true when the list was loaded. */
  inUse?: ReadonlySet<string> | undefined;
  /** How many sessions match in all, loaded or not. */
  total: number;
  sort: Sort;
  order: Order;
  onSort: (sort: Sort, order: Order) => void;
  onNearEnd: () => void;
  loadingMore: boolean;
}

function accountOf(row: SessionSummary): string {
  return row.account_name ?? row.account_email ?? "";
}

export function SessionsTable({ rows, inUse, total, sort, order, onSort, onNearEnd, loadingMore }: SessionsTableProps) {
  function sortBy(next: Sort) {
    if (next === sort) onSort(sort, order === "asc" ? "desc" : "asc");
    else onSort(next, next === "title" ? "asc" : DEFAULT_SORT.order);
  }

  return (
    <div
      role="table"
      aria-label="Sessions"
      aria-rowcount={total + 1}
      className="flex h-[calc(100vh-300px)] min-h-[360px] min-w-[980px] flex-col overflow-hidden rounded-panel border border-line bg-surface"
    >
      <div role="row" aria-rowindex={1} className={cn(COLUMNS, "border-b border-line py-3 text-[12px] text-quiet")}>
        {HEADERS.map(({ label, sort: key, align }) => (
          <div
            key={label}
            role="columnheader"
            aria-sort={key === undefined || key !== sort ? undefined : order === "asc" ? "ascending" : "descending"}
            className={cn("px-4 font-medium", align === "right" && "text-right")}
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
                  "flex w-full items-center gap-1 rounded-control hover:text-ink",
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
          const surface = SURFACE[row.surfaces[0] ?? ""];
          return (
            <div
              role="row"
              aria-rowindex={index + 2}
              className={cn(COLUMNS, "h-full items-center border-b border-rule hover:bg-hover")}
            >
              <div role="cell" className="min-w-0 px-4">
                <div className="flex items-center gap-2 leading-[18px]">
                  <Link
                    to="/sessions/$key"
                    params={{ key: row.key }}
                    className="min-w-0 truncate font-medium text-ink hover:underline"
                  >
                    {row.title ?? "Untitled session"}
                  </Link>
                  {row.shared_by != null && (
                    <span
                      title={row.shared_at == null ? undefined : `Shared ${formatMoment(row.shared_at)}`}
                      className="-my-px shrink-0 rounded-[10px] bg-rule px-2 py-0.5 text-[12px] leading-4 text-body-2"
                    >
                      Shared by {row.shared_by}
                    </span>
                  )}
                  {(inUse?.has(row.key) ?? row.live) && <InUseTag />}
                </div>
                {row.preview !== null && (
                  <div className="mt-0.5 max-w-[460px] truncate text-[13px] text-quiet">{row.preview}</div>
                )}
              </div>
              <div role="cell" className="flex min-w-0 items-center gap-2 px-4 whitespace-nowrap">
                <AgentMark agent={row.agent} className="rounded-[3px]" />
                <span className="truncate">
                  {agentName(row.agent) === row.agent ? row.agent_name : agentName(row.agent)}
                </span>
                {surface !== undefined && <Badge tag>{surface}</Badge>}
              </div>
              <div role="cell" className="truncate px-4 whitespace-nowrap">
                {accountOf(row)}
              </div>
              <div
                role="cell"
                title={row.cwd ?? undefined}
                className="truncate px-4 font-mono text-code whitespace-nowrap text-body-2"
              >
                {projectName(row.cwd)}
              </div>
              <div role="cell" className="px-4 text-right whitespace-nowrap tabular-nums">
                {formatTokens(row.est_tokens)}
              </div>
              <div
                role="cell"
                title={formatMoment(row.updated_at)}
                className="truncate px-4 text-right whitespace-nowrap text-quiet"
              >
                {relativeShort(row.updated_at)}
              </div>
            </div>
          );
        }}
      />
      {loadingMore && (
        <div className="border-t border-line px-4 py-2 text-meta text-quiet">
          <Spinner label="Loading more sessions" />
        </div>
      )}
    </div>
  );
}
