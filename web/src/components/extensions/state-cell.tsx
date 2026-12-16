import { cn } from "../../lib/cn";
import type { CellState } from "../../lib/extensions";
import { RELEASE_TWO } from "../ui/button";

/** What each state of a cell is called on a screen: skills are installed, MCP servers are set up. */
export interface StateWords {
  same: string;
  differs: string;
  absent: string;
}

export const SKILL_WORDS: StateWords = { same: "Installed", differs: "Differs", absent: "Not installed" };
export const MCP_WORDS: StateWords = { same: "Set up", differs: "Different settings", absent: "Not set up" };

/** The 14 px mark of a state: filled when it is the same, a thick amber ring when it differs, a dashed ring when absent. */
export function Dot({ state, className }: { state: CellState; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "box-border size-[14px] shrink-0 rounded-full",
        state === "same" && "bg-ink",
        state === "differs" && "border-[3px] border-ring-differs",
        state === "absent" && "border-[1.5px] border-dashed border-dot-off",
        className,
      )}
    />
  );
}

/** A state as a mark and a word: the colour helps, but the shape and the word carry the meaning (SDD 13.6). */
export function StateWord({ state, words }: { state: CellState; words: StateWords }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2",
        state === "differs" && "font-medium text-caution-fg",
        state === "absent" && "text-quiet",
      )}
    >
      <Dot state={state} />
      {words[state]}
    </span>
  );
}

/** The dashed "Add" pill of a skill that a place does not have. Adding is release 2, so it is drawn and disabled. */
export function AddPill({ label }: { label: string }) {
  return (
    <button
      type="button"
      disabled
      title={RELEASE_TWO}
      aria-label={label}
      className="inline-flex h-[30px] items-center gap-2 rounded-[15px] border border-dashed border-[color:var(--color-dashed)] bg-surface py-0 pr-2.5 pl-1.5 text-[13px] text-body-2 disabled:cursor-not-allowed disabled:opacity-60"
    >
      <Dot state="absent" />
      Add
    </button>
  );
}

/** The three states of a skills matrix, spelled out above it. */
export function Legend() {
  const item = "inline-flex items-center gap-2";
  return (
    <ul aria-label="What the marks mean" className="m-0 flex list-none flex-wrap gap-5 p-0 text-[13px] text-body-2">
      <li className={item}>
        <Dot state="same" />
        Installed, same as the others
      </li>
      <li className={item}>
        <Dot state="differs" />
        Installed, contents differ
      </li>
      <li className={item}>
        <Dot state="absent" />
        Not installed
      </li>
    </ul>
  );
}
