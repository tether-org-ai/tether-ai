import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import type { Column, Matrix, Row } from "../../lib/extensions";
import { AgentMark } from "../agent-mark";
import { READ_ONLY } from "./read-only";
import { AddPill, StateWord, type StateWords } from "./state-cell";

export interface Target {
  to: "/skills/$name" | "/mcp/$name";
  name: string;
  place: string;
}

interface MatrixTableProps {
  matrix: Matrix;
  /** What the rows are, for the label and the messages: "skills" or "MCP servers". */
  noun: string;
  /** The heading of the first column: "Skill" or "Server". */
  heading: string;
  words: StateWords;
  /** The link from a name (and a place) to its detail. */
  linkTo: (name: string, columnId: string) => Target;
  /** The row that is open, and which of its places. */
  selected?: { name: string; place: string | undefined };
  /** The small line under a name. */
  note: (row: Row) => ReactNode;
  noteClassName: string;
  /** Skills show the profile under each agent; a missing skill has an Add pill, except where only a plugin can add. */
  profiles: boolean;
  /** MCP servers have a column of checkboxes to pick servers to copy, disabled in the beta. */
  selectColumn: boolean;
  minWidth: number;
}

/** Whether a place is the person's to fill, not one of plugins or of what the agent has built in. */
const isOwn = (column: Column) => column.scope !== "plugin" && column.scope !== "system";

function ColumnHeader({ column, profile }: { column: Column; profile: boolean }) {
  const agent = column.agent_names[0];
  // The label starts with the agent, which is already above it.
  const plugins = isOwn(column) ? null : column.label.split(" · ").slice(1).join(" · ");
  return (
    <th scope="col" className="border-b border-line px-3 py-[14px] font-medium" title={column.path}>
      <span className="inline-flex items-center gap-2 text-ink">
        <AgentMark agent={column.agents[0] ?? ""} />
        {agent ?? column.label}
      </span>
      {(profile || plugins !== null) && agent !== undefined && (
        <div className="font-normal">{plugins ?? column.label}</div>
      )}
    </th>
  );
}

function DetailLink({ target, label, children }: { target: Target; label: string; children: ReactNode }) {
  const className = "text-inherit no-underline hover:underline";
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

/** Names down the side, places across the top, and in each cell whether the name is the same, differs, or is absent. */
/** The line under a row's name: at most two lines, with all of it as the hover text when it is a plain string. */
function NoteLine({ children, className }: { children: ReactNode; className: string }) {
  return (
    <div
      className={cn("mt-0.5 line-clamp-2 text-quiet", className)}
      title={typeof children === "string" ? children : undefined}
    >
      {children}
    </div>
  );
}

export function MatrixTable({
  matrix,
  noun,
  heading,
  words,
  linkTo,
  selected,
  note,
  noteClassName,
  profiles,
  selectColumn,
  minWidth,
}: MatrixTableProps) {
  const nameCell = selectColumn ? "px-3" : "px-[18px]";
  return (
    <table className="w-full border-collapse" style={{ minWidth }}>
      <caption className="sr-only">{noun} by place: whether each is installed or set up, differs, or is absent</caption>
      <thead>
        <tr className="text-left text-[12px] text-quiet">
          {selectColumn && (
            <th scope="col" className="box-content w-7 border-b border-line py-[14px] pr-2 pl-[18px]">
              <span className="sr-only">Select</span>
            </th>
          )}
          <th scope="col" className={cn("border-b border-line py-[14px] font-medium", nameCell)}>
            {heading}
          </th>
          {matrix.columns.map((column) => (
            <ColumnHeader key={column.id} column={column} profile={profiles} />
          ))}
        </tr>
      </thead>
      <tbody>
        {matrix.rows.map((row) => {
          const first = matrix.columns.find((column) => row.cells[column.id]?.state !== "absent");
          const open = selected?.name === row.name;
          return (
            <tr key={row.name} aria-selected={open || undefined} className={cn(open && "bg-selected")}>
              {selectColumn && (
                <td className="border-b border-rule py-[14px] pr-2 pl-[18px]">
                  <input
                    type="checkbox"
                    disabled
                    title={READ_ONLY}
                    aria-label={`Select ${row.name}`}
                    className="m-0 size-[17px] accent-ink"
                  />
                </td>
              )}
              <th scope="row" className={cn("border-b border-rule py-[14px] text-left font-normal", nameCell)}>
                {first === undefined ? (
                  <div className="font-mono text-[13px] font-medium">{row.name}</div>
                ) : (
                  <Link
                    to={linkTo(row.name, first.id).to}
                    params={{ name: row.name }}
                    search={{ place: first.id }}
                    className="block font-mono text-[13px] font-medium text-ink no-underline hover:underline"
                  >
                    {row.name}
                  </Link>
                )}
                <NoteLine className={noteClassName}>{note(row)}</NoteLine>
              </th>
              {matrix.columns.map((column) => {
                const state = row.cells[column.id]?.state ?? "absent";
                const chosen = open && selected.place === column.id;
                return (
                  <td key={column.id} className="border-b border-rule px-3 py-[14px] text-[13px] whitespace-nowrap">
                    {state === "absent" ? (
                      profiles && isOwn(column) ? (
                        <AddPill label={`Add ${row.name} to ${column.label}`} />
                      ) : (
                        <StateWord state="absent" words={words} />
                      )
                    ) : (
                      <span className={cn(chosen && "underline decoration-1 underline-offset-4")}>
                        <DetailLink
                          target={linkTo(row.name, column.id)}
                          label={`${row.name}, ${column.label}: ${words[state]}`}
                        >
                          <StateWord state={state} words={words} />
                        </DetailLink>
                      </span>
                    )}
                  </td>
                );
              })}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
