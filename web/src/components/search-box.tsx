import { useId, useRef, useState, type KeyboardEvent, type SyntheticEvent } from "react";
import { flushSync } from "react-dom";

import { cn } from "../lib/cn";
import { MAX_QUERY } from "../lib/search";
import { complete, useSuggestions, type Suggestion } from "../lib/suggestions";
import { SearchIcon } from "./shell/icons";
import { SuggestionRow } from "./suggestion-row";

const NONE = -1;

/**
 * The box of the search page, with a list under it: the filters, then the values of the one being typed (SDD 13.5).
 * Nothing in the list is chosen until an arrow key or the mouse chooses it, so Enter searches for the text as typed.
 */
export function SearchBox({
  value,
  onChange,
  onSearch,
}: {
  value: string;
  onChange: (value: string) => void;
  /** A whole filter was chosen from the list: search with it now. */
  onSearch: (value: string) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [caret, setCaret] = useState(value.length);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(NONE);
  const { token, items } = useSuggestions(value, caret);
  const shown = open && items.length > 0;
  const current = shown && active < items.length ? active : NONE;

  function show() {
    setOpen(true);
    setActive(NONE);
  }

  function followCaret(event: SyntheticEvent<HTMLInputElement>) {
    const now = event.currentTarget.selectionStart ?? event.currentTarget.value.length;
    if (now === caret) return;
    setCaret(now);
    setActive(NONE);
  }

  function choose(suggestion: Suggestion) {
    const next = complete(value, token, suggestion);
    // The text has to be in the box before the caret can be put in it.
    flushSync(() => {
      onChange(next.text);
      setCaret(next.caret);
      setActive(NONE);
      setOpen(!suggestion.done);
    });
    input.current?.setSelectionRange(next.caret, next.caret);
    if (suggestion.done) onSearch(next.text);
  }

  function highlight(index: number) {
    setActive(index);
    document.getElementById(`${id}-${String(index)}`)?.scrollIntoView({ block: "nearest" });
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    const last = items.length - 1;
    if (event.key === "ArrowDown" && !shown) show();
    else if (event.key === "ArrowDown") highlight(current >= last ? 0 : current + 1);
    else if (event.key === "ArrowUp" && shown) highlight(current <= 0 ? last : current - 1);
    else if (event.key === "Escape" && shown) setOpen(false);
    else if (event.key === "Enter") {
      const suggestion = items[current];
      if (suggestion === undefined) {
        setOpen(false);
        return; // the form searches for what was typed
      }
      choose(suggestion);
    } else return;
    event.preventDefault();
  }

  return (
    <div className="relative max-w-[666px] flex-[1_1_346px]">
      <label className="flex h-[45px] items-center gap-2 rounded-button border-[1.5px] border-ink bg-surface px-3 text-quiet">
        <SearchIcon />
        <input
          ref={input}
          id="search-box"
          type="search"
          role="combobox"
          aria-label="Search sessions"
          aria-expanded={shown}
          aria-controls={`${id}-list`}
          aria-activedescendant={current === NONE ? undefined : `${id}-${String(current)}`}
          aria-autocomplete="list"
          value={value}
          maxLength={MAX_QUERY}
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            onChange(event.target.value);
            setCaret(event.target.selectionStart ?? event.target.value.length);
            show();
          }}
          onSelect={followCaret}
          onClick={show}
          onBlur={() => {
            setOpen(false);
          }}
          onKeyDown={onKeyDown}
          className="min-w-0 flex-1 border-0 bg-transparent px-0.5 py-px text-ink outline-none"
        />
      </label>
      {shown && (
        <ul
          id={`${id}-list`}
          role="listbox"
          aria-label="Suggestions"
          // A press on the list must not take the focus, which would close it before the click.
          onMouseDown={(event) => {
            event.preventDefault();
          }}
          className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-80 overflow-auto rounded-panel border border-line bg-surface p-1"
        >
          {items.map((suggestion, index) => (
            <li
              key={suggestion.id}
              id={`${id}-${String(index)}`}
              role="option"
              aria-selected={index === current}
              onMouseMove={() => {
                setActive(index);
              }}
              onClick={() => {
                choose(suggestion);
              }}
              className={cn(
                "flex cursor-pointer items-baseline gap-3 rounded-control px-3 py-2 text-body",
                index === current && "bg-selected",
              )}
            >
              <SuggestionRow suggestion={suggestion} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
