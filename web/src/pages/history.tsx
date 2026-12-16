import * as Tabs from "@radix-ui/react-tabs";
import { useState } from "react";

import { Page } from "../components/shell/page";
import { Table, Td, Th, Tr } from "../components/ui/table";

const VIEWS = [
  {
    value: "all",
    label: "All changes",
    empty: "Nothing has been changed yet. Changes you make in release 2 will show here.",
  },
  {
    value: "deleted",
    label: "Deleted items",
    empty: "Nothing has been deleted yet. Sessions you delete in release 2 will show here, to restore for 30 days.",
  },
] as const;

/**
 * `/history`: every change Tether.ai made to agent files, with undo (SDD 13.2). Release 1 only reads, so the table has
 * its columns and one empty row; the rows, and the Undo and Restore buttons, come with release 2.
 */
export function HistoryPage() {
  const [view, setView] = useState<string>("all");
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
                <Tr>
                  <Td colSpan={5} className="border-b-0 px-[18px] py-10 text-center text-quiet">
                    {empty}
                  </Td>
                </Tr>
              </tbody>
            </Table>
          </Tabs.Content>
        ))}
      </Page>
    </Tabs.Root>
  );
}
