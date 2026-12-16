import { Check, Diff, Minus } from "lucide-react";

import { cn } from "../../lib/cn";
import { STATE_TEXT, type CellState } from "../../lib/extensions";

const ICON = { same: Check, differs: Diff, absent: Minus } as const;
const TONE: Record<CellState, string> = { same: "text-ok", differs: "text-warn", absent: "text-muted" };

/** A cell's state as an icon and a word. The colour helps, but the shape and the word carry the meaning. */
export function StateMark({ state, className }: { state: CellState; className?: string }) {
  const Icon = ICON[state];
  return (
    <span className={cn("inline-flex items-center gap-1.5", TONE[state], className)}>
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      <span>{STATE_TEXT[state].label}</span>
    </span>
  );
}

export function Legend() {
  return (
    <ul aria-label="What the cells mean" className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted">
      {(Object.keys(STATE_TEXT) as CellState[]).map((state) => (
        <li key={state} className="flex items-center gap-2">
          <StateMark state={state} />
          <span>{STATE_TEXT[state].meaning}</span>
        </li>
      ))}
    </ul>
  );
}
