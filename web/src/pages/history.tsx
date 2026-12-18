import * as Tabs from "@radix-ui/react-tabs";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { UndoControl } from "../components/changes/undo-control";
import { Page } from "../components/shell/page";
import { Table, Td, Th, Tr } from "../components/ui/table";
import { operationsQuery, statusText, type Operation } from "../lib/changes";
import { formatMoment } from "../lib/format";
import { describeError } from "../lib/problem";

const VIEWS = [
  {
    value: "all",
    label: "All changes",
    empty: "Nothing has been changed yet. Changes Tether.ai makes will show here.",
  },
  {
    value: "deleted",
    label: "Deleted items",
    empty: "Nothing has been deleted yet. Sessions you delete will show here, to restore for 30 days.",
  },
] as const;

/** Where a change happened: its file, or how many files it touched. */
function whereText(operation: Operation): string {
  const [first] = operation.paths;
  if (first === undefined) return "";
  return operation.paths.length === 1 ? first : `${first} and ${String(operation.paths.length - 1)} more`;
}

/** `/history`: every change Tether.ai made to agent files, newest first, each with Undo while its copy is kept (SDD 13.2). */
export function HistoryPage() {
  const [view, setView] = useState<string>("all");
  const history = useQuery(operationsQuery);
  const operations = history.data ?? [];
  /** The changes a tab lists: all of them, or the deleted sessions that can still be restored. */
  const shown = (tab: string) =>
    tab === "deleted" ? operations.filter((o) => o.kind === "delete" && o.undoable) : operations;
  return (
    <Tabs.Root value={view} onValueChange={setView}>
      <Page
        title="History"
        width={1180}
        subtitle="Every change tether.ai made. A copy of each file is kept, so any change can be undone for 30 days."
        actions={
          <Tabs.List aria-label="Filter history" className="flex rounded-[9px] bg-track p-[3px]">
            {VIEWS.map(({ value, label }) => (
              <Tabs.Trigger
                key={value}
                value={value}
                className="h-[34px] rounded-[7px] px-3.5 text-body-2 data-[state=active]:bg-surface data-[state=active]:font-medium data-[state=active]:text-ink"
              >
                {label}
              </Tabs.Trigger>
            ))}
          </Tabs.List>
        }
      >
        {VIEWS.map(({ value, empty }) => (
          <Tabs.Content
            key={value}
            value={value}
            className="overflow-x-auto rounded-panel border border-line bg-surface"
          >
            <Table aria-label={value === "all" ? "All changes" : "Deleted items"} className="min-w-[860px]">
              <thead>
                <tr>
                  {["When", "Change", "Where", "Result"].map((heading) => (
                    <Th key={heading} className="px-[18px] leading-[normal]">
                      {heading}
                    </Th>
                  ))}
                  <Th className="px-[18px] leading-[normal]">
                    <span className="sr-only">Actions</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {shown(value).length > 0 ? (
                  shown(value).map((operation) => (
                    <Tr key={operation.id}>
                      <Td className="px-[18px] whitespace-nowrap">{formatMoment(operation.started_at)}</Td>
                      <Td className="px-[18px]">{operation.title}</Td>
                      <Td className="px-[18px] font-mono text-meta break-all">{whereText(operation)}</Td>
                      <Td className="px-[18px]">
                        {statusText(operation.status)}
                        {operation.error ? <span className="block text-meta text-quiet">{operation.error}</span> : null}
                      </Td>
                      <Td className="px-[18px] text-right">
                        {operation.undoable ? (
                          <UndoControl operation={operation} restore={value === "deleted"} />
                        ) : null}
                      </Td>
                    </Tr>
                  ))
                ) : (
                  <Tr>
                    <Td colSpan={5} className="border-b-0 px-[18px] py-10 text-center text-quiet">
                      {history.isError ? describeError(history.error) : empty}
                    </Td>
                  </Tr>
                )}
              </tbody>
            </Table>
          </Tabs.Content>
        ))}
      </Page>
    </Tabs.Root>
  );
}
