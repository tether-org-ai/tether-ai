import { Link } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";

import { STATE_TEXT, type Cell, type Column, type Matrix } from "../../lib/extensions";
import { Legend, StateMark } from "./state-cell";

interface MatrixTableProps {
  matrix: Matrix;
  /** What the rows are, for the label and the messages: "skills" or "MCP servers". */
  noun: string;
  /** The link from a name (and a place) to its detail. */
  linkTo: (name: string, columnId: string) => { to: "/skills/$name" | "/mcp/$name"; name: string; place: string };
  /** A small extra beside a present cell's state, such as a transport. */
  cellNote?: (cell: Cell) => ReactNode;
}

function ColumnHeader({ column }: { column: Column }) {
  return (
    <th
      scope="col"
      className="min-w-40 border-b border-border bg-surface-2 px-3 py-2 text-left align-bottom font-semibold"
    >
      <span className="block">{column.label}</span>
      <span title={column.path} className="block max-w-56 truncate text-xs font-normal text-muted">
        {column.path}
      </span>
    </th>
  );
}

/** Names down the side, places across the top, and in each cell whether the name is the same, differs, or is absent. */
export function MatrixTable({ matrix, noun, linkTo, cellNote }: MatrixTableProps) {
  const [filter, setFilter] = useState("");
  const needle = filter.trim().toLowerCase();
  const rows = matrix.rows.filter((row) => row.name.toLowerCase().includes(needle));

  return (
    <div className="flex min-h-0 flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm">
          Filter by name
          <input
            type="search"
            value={filter}
            onChange={(event) => {
              setFilter(event.target.value);
            }}
            className="h-8 rounded-md border border-border bg-surface px-2"
          />
        </label>
        <p role="status" className="text-sm text-muted">
          {rows.length} of {matrix.rows.length} {noun}
        </p>
      </div>
      <Legend />
      {rows.length === 0 ? (
        <p className="text-muted">No {noun} match this name.</p>
      ) : (
        <div className="min-h-0 overflow-auto rounded-lg border border-border bg-surface">
          <table className="w-full border-collapse text-sm">
            <caption className="sr-only">{noun} by place: whether each is the same, differs or is absent</caption>
            <thead>
              <tr>
                <th
                  scope="col"
                  className="sticky left-0 z-10 min-w-48 border-b border-border bg-surface-2 px-3 py-2 text-left align-bottom font-semibold"
                >
                  Name
                </th>
                {matrix.columns.map((column) => (
                  <ColumnHeader key={column.id} column={column} />
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.name} className="border-b border-border last:border-b-0 hover:bg-surface-2">
                  <th scope="row" className="sticky left-0 z-10 bg-surface px-3 py-2 text-left font-medium">
                    {row.name}
                  </th>
                  {matrix.columns.map((column) => {
                    const cell = row.cells[column.id];
                    const state = cell?.state ?? "absent";
                    return (
                      <td key={column.id} className="px-3 py-2">
                        {state === "absent" ? (
                          <StateMark state="absent" />
                        ) : (
                          <DetailLink
                            target={linkTo(row.name, column.id)}
                            label={`${row.name}, ${column.label}: ${STATE_TEXT[state].label}`}
                          >
                            <StateMark state={state} />
                          </DetailLink>
                        )}
                        {cell !== undefined && state !== "absent" && cellNote !== undefined && (
                          <span className="ml-2 text-xs text-muted">{cellNote(cell)}</span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function DetailLink({
  target,
  label,
  children,
}: {
  target: { to: "/skills/$name" | "/mcp/$name"; name: string; place: string };
  label: string;
  children: ReactNode;
}) {
  const className = "hover:underline";
  return target.to === "/skills/$name" ? (
    <Link
      to="/skills/$name"
      params={{ name: target.name }}
      search={{ place: target.place }}
      aria-label={label}
      className={className}
    >
      {children}
    </Link>
  ) : (
    <Link
      to="/mcp/$name"
      params={{ name: target.name }}
      search={{ place: target.place }}
      aria-label={label}
      className={className}
    >
      {children}
    </Link>
  );
}
