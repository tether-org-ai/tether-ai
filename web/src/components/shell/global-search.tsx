import { SearchIcon } from "./icons";

/** ⌘ on a Mac, Ctrl everywhere else: the key the person will press. */
const KEY = typeof navigator !== "undefined" && /mac/i.test(navigator.platform) ? "⌘ K" : "Ctrl K";

/**
 * The search bar of the top bar. It looks like a box to type in, but it is one button that opens the command palette,
 * as Ctrl K does: there is a single place to type, which also finds screens and sessions along the way.
 */
export function GlobalSearch({ onOpenPalette }: { onOpenPalette: () => void }) {
  return (
    <div role="search" aria-label="Quick search" className="flex max-w-[586px] min-w-[320px] flex-1">
      <button
        type="button"
        aria-haspopup="dialog"
        onClick={onOpenPalette}
        className="flex h-[42px] min-w-0 flex-1 cursor-text items-center gap-2 rounded-button border border-control-edge bg-hover px-3 text-left text-quiet hover:border-quiet"
      >
        <SearchIcon />
        <span className="min-w-0 flex-1 truncate">Search every message, title and project</span>
        <kbd className="rounded-[4px] border border-control-edge bg-surface px-1.5 py-px font-mono text-[12px] text-ink">
          {KEY}
        </kbd>
      </button>
    </div>
  );
}
