import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useId, useRef, useState, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";

import { api } from "../../api/client";
import { agentName } from "../../lib/agents";
import { cn } from "../../lib/cn";
import { useDebounced } from "../../lib/debounce";
import { projectName, relativeTime } from "../../lib/format";
import { buildItems, type FoundSession, type PaletteItem } from "../../lib/palette";
import { unwrap } from "../../lib/problem";
import { complete, useSuggestions } from "../../lib/suggestions";
import { SuggestionRow } from "../suggestion-row";
import { Dialog } from "../ui/dialog";

const PAUSE_MS = 200;
const SESSIONS_SHOWN = 6;

/** Sessions that match the typed text, for the palette. Its key starts with `search`, so index events refresh it. */
function useFoundSessions(text: string): FoundSession[] {
  const typed = useDebounced(text.trim(), PAUSE_MS);
  const found = useQuery({
    queryKey: ["search", "palette", typed],
    enabled: typed.length >= 2,
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/search", { params: { query: { q: typed, limit: SESSIONS_SHOWN } }, signal })),
  });
  if (typed.length < 2) return [];
  return (found.data?.results ?? []).map(({ session }) => ({
    key: session.key,
    title: session.title,
    detail: [
      agentName(session.agent) === session.agent ? session.agent_name : agentName(session.agent),
      projectName(session.cwd),
      relativeTime(session.updated_at),
    ]
      .filter((part) => part !== "")
      .join(" · "),
  }));
}

/** Ctrl/⌘ K: go to a screen or a session by typing (SDD 13.2). Arrow keys move, Enter goes, Escape closes. */
export function CommandPalette({
  open,
  onOpenChange,
  onSignOut,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSignOut: () => void;
}) {
  const navigate = useNavigate();
  const id = useId();
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const [caret, setCaret] = useState(0);
  const sessions = useFoundSessions(text);
  const { token, items: suggestions } = useSuggestions(text, caret);
  const items = buildItems(text, sessions, suggestions);
  const current = Math.min(active, items.length - 1);

  function close() {
    onOpenChange(false);
    setText("");
    setActive(0);
  }

  function go(item: PaletteItem) {
    if (item.kind === "filter") {
      // The palette stays: the filter is in the box, and the sessions it finds take the place of the values.
      const next = complete(text, token, item.suggestion);
      flushSync(() => {
        setText(next.text);
        setCaret(next.caret);
        setActive(0);
      });
      input.current?.setSelectionRange(next.caret, next.caret);
      return;
    }
    close();
    switch (item.kind) {
      case "screen":
        void navigate({ to: item.to });
        break;
      case "session":
        void navigate({ to: "/sessions/$key", params: { key: item.sessionKey } });
        break;
      case "search":
        void navigate({ to: "/search", search: { q: item.q } });
        break;
      case "action":
        onSignOut();
        break;
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    const last = items.length - 1;
    if (event.key === "ArrowDown") setActive(current >= last ? 0 : current + 1);
    else if (event.key === "ArrowUp") setActive(current <= 0 ? last : current - 1);
    else if (event.key === "Home") setActive(0);
    else if (event.key === "End") setActive(last);
    else if (event.key === "Enter") {
      const item = items[current];
      if (item !== undefined) go(item);
    } else return;
    event.preventDefault();
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (next) onOpenChange(true);
        else close();
      }}
      title="Go to"
      flush
      className="top-[18%] translate-y-0"
    >
      <div className="flex flex-col pt-3">
        <input
          ref={input}
          role="combobox"
          aria-label="Go to a screen or a session"
          aria-expanded
          aria-controls={`${id}-list`}
          aria-activedescendant={items[current] === undefined ? undefined : `${id}-${String(current)}`}
          aria-autocomplete="list"
          value={text}
          placeholder="Type a screen or what a session is about"
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            setText(event.target.value);
            setCaret(event.target.selectionStart ?? event.target.value.length);
            setActive(0);
          }}
          onSelect={(event) => {
            setCaret(event.currentTarget.selectionStart ?? text.length);
          }}
          onKeyDown={onKeyDown}
          className="mx-4 mb-2 h-10 rounded-button border border-control-edge bg-surface px-3 text-body"
        />
        <ul
          id={`${id}-list`}
          role="listbox"
          aria-label="Results"
          // A press on the list leaves the focus in the box, to go on typing after a filter's value is chosen.
          onMouseDown={(event) => {
            event.preventDefault();
          }}
          className="max-h-80 overflow-auto border-t border-line p-1"
        >
          {items.map((item, index) => (
            <li
              key={item.id}
              id={`${id}-${String(index)}`}
              role="option"
              aria-selected={index === current}
              onMouseMove={() => {
                setActive(index);
              }}
              onClick={() => {
                go(item);
              }}
              className={cn(
                "flex cursor-pointer items-baseline gap-3 rounded-control px-3 py-2 text-body",
                index === current && "bg-selected",
              )}
            >
              {item.kind === "filter" ? (
                <SuggestionRow suggestion={item.suggestion} />
              ) : (
                <span className="min-w-0 truncate">{item.label}</span>
              )}
              {item.kind === "session" && <span className="ml-auto shrink-0 text-label text-quiet">{item.detail}</span>}
              {item.kind === "screen" && <span className="ml-auto shrink-0 text-label text-quiet">Screen</span>}
              {item.kind === "action" && <span className="ml-auto shrink-0 text-label text-quiet">Action</span>}
            </li>
          ))}
          {items.length === 0 && <li className="px-3 py-2 text-body text-quiet">Nothing matches.</li>}
        </ul>
      </div>
    </Dialog>
  );
}
