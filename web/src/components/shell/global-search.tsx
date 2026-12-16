import { useNavigate } from "@tanstack/react-router";
import { useState, type SubmitEvent } from "react";

import { MAX_QUERY } from "../../lib/search";
import { SearchIcon } from "./icons";

/** ⌘ on a Mac, Ctrl everywhere else: the key the person will press. */
const KEY = typeof navigator !== "undefined" && /mac/i.test(navigator.platform) ? "⌘ K" : "Ctrl K";

/**
 * The search box of the top bar: Enter searches every session. The key hint at its end is a button that opens the
 * command palette, which is also what Ctrl K does.
 */
export function GlobalSearch({ onOpenPalette }: { onOpenPalette: () => void }) {
  const navigate = useNavigate();
  const [text, setText] = useState("");

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const q = text.trim();
    if (q === "") return;
    setText("");
    void navigate({ to: "/search", search: { q } });
  }

  return (
    <form
      role="search"
      aria-label="Quick search"
      onSubmit={submit}
      className="flex h-[42px] max-w-[586px] min-w-[320px] flex-1 items-center gap-2 rounded-button border border-control-edge bg-hover px-3 text-quiet focus-within:border-ink"
    >
      <label htmlFor="global-search" className="sr-only">
        Search all sessions
      </label>
      <SearchIcon />
      <input
        id="global-search"
        type="search"
        value={text}
        maxLength={MAX_QUERY}
        placeholder="Search every message, title and project"
        autoComplete="off"
        spellCheck={false}
        onChange={(event) => {
          setText(event.target.value);
        }}
        className="min-w-0 flex-1 bg-transparent text-ink outline-none"
      />
      <button
        type="button"
        onClick={onOpenPalette}
        aria-label="Go to a screen or a session (Ctrl K)"
        title="Go to… (Ctrl K or ⌘ K)"
        className="rounded-[4px] border border-control-edge bg-surface px-1.5 py-px font-mono text-[12px] text-ink"
      >
        {KEY}
      </button>
    </form>
  );
}
