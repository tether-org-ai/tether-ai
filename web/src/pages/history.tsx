import { History } from "lucide-react";

/**
 * `/history`: the operations Tether.ai has done to agent files, with undo (SDD 13.2). Release 1 only reads, so there
 * are none; the screen says so, and what will appear here.
 */
export function HistoryPage() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <h1 className="text-xl font-semibold">History</h1>
      <section
        aria-label="Operations"
        className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-border p-10 text-center"
      >
        <History aria-hidden="true" className="size-8 text-muted" />
        <h2 className="text-base font-semibold">Nothing has been changed</h2>
        <p className="max-w-md text-sm text-muted">
          In this version Tether.ai only reads your agents&rsquo; files, so there is nothing to undo. When it can change
          sessions, skills and MCP servers, every change will be listed here with its time and a button to undo it.
        </p>
      </section>
    </div>
  );
}
