import { cn } from "../../lib/cn";

export type DotState = "same" | "differs" | "absent";

const WORDS: Record<DotState, string> = { same: "Same", differs: "Differs", absent: "Not installed" };

/** A coloured dot and the word for it: colour is never the only signal (SDD 13.6). */
export function StateDot({ state, className }: { state: DotState; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 text-meta text-body-2", className)}>
      <span
        aria-hidden="true"
        className={cn(
          "size-2.5 rounded-full",
          state === "same" && "bg-success-fg",
          state === "differs" && "border-2 border-ring-differs bg-caution-bg",
          state === "absent" && "bg-dot-off",
        )}
      />
      {WORDS[state]}
    </span>
  );
}
