import { useNavigate } from "@tanstack/react-router";
import { Command, Search } from "lucide-react";
import { useState, type SubmitEvent } from "react";

import { MAX_QUERY } from "../../lib/search";

/** The search box of the top bar: Enter searches every session. The button beside it opens the command palette. */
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
    <div className="mr-auto flex min-w-0 items-center gap-2">
      <form role="search" aria-label="Quick search" onSubmit={submit} className="relative w-full max-w-sm">
        <label htmlFor="global-search" className="sr-only">
          Search all sessions
        </label>
        <Search aria-hidden="true" className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted" />
        <input
          id="global-search"
          type="search"
          value={text}
          maxLength={MAX_QUERY}
          placeholder="Search all sessions"
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            setText(event.target.value);
          }}
          className="h-9 w-full rounded-md border border-border bg-surface pr-3 pl-8 text-sm"
        />
      </form>
      <button
        type="button"
        onClick={onOpenPalette}
        aria-label="Go to a screen or a session (Ctrl K)"
        title="Go to… (Ctrl K or ⌘ K)"
        className="inline-flex h-9 items-center gap-1 rounded-md border border-border px-2 text-xs text-muted hover:bg-surface-2"
      >
        <Command aria-hidden="true" className="size-3.5" />K
      </button>
    </div>
  );
}
