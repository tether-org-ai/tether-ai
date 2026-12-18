// Docs search. Pagefind's script and index are fetched only when the dialog first opens.
import * as Dialog from "@radix-ui/react-dialog";
import { useEffect, useId, useRef, useState } from "react";
import { useNavigate } from "react-router";

type Part = { url: string; title: string; excerpt: string };
type PageData = { url: string; excerpt: string; meta: { title?: string }; sub_results: Part[] };
type Pagefind = { search(term: string): Promise<{ results: { data(): Promise<PageData> }[] }> };
type Option = Part & { page: string };

let loading: Promise<Pagefind> | undefined;
const loadPagefind = () =>
  (loading ??= import(/* @vite-ignore */ `${import.meta.env.BASE_URL}pagefind/pagefind.js`).catch((error: unknown) => {
    loading = undefined;
    throw error;
  }) as Promise<Pagefind>);

/** Pagefind gives addresses with the site's base; the router adds the base itself. */
const routerPath = (url: string) => url.replace(import.meta.env.BASE_URL, "/");

async function search(term: string): Promise<Option[]> {
  const { results } = await (await loadPagefind()).search(term);
  const found = await Promise.all(results.slice(0, 8).map((result) => result.data()));
  return found.flatMap((data) =>
    data.sub_results.slice(0, 3).map((part) => ({ ...part, page: data.meta.title ?? part.title })),
  );
}

export function SearchDialog() {
  const [mounted, setMounted] = useState(false);
  const [mac, setMac] = useState(false);
  const [open, setOpen] = useState(false);
  const [term, setTerm] = useState("");
  const [found, setFound] = useState<{ term: string; options: Option[] } | null>(null);
  const [failed, setFailed] = useState(false);
  const [active, setActive] = useState(0);
  const latest = useRef("");
  const list = useId();
  const navigate = useNavigate();

  useEffect(() => {
    setMounted(true);
    setMac(/Mac|iPhone|iPad/.test(navigator.platform));
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  async function change(value: string) {
    setTerm(value);
    latest.current = value;
    if (!value.trim()) return setFound(null);
    try {
      const options = await search(value);
      if (latest.current !== value) return;
      setFound({ term: value, options });
      setActive(0);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }

  function go(option: Option) {
    setOpen(false);
    void navigate(routerPath(option.url));
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const options = found?.options ?? [];
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      if (options.length) setActive((i) => (i + step + options.length) % options.length);
    } else if (event.key === "Enter" && options[active]) {
      event.preventDefault();
      go(options[active]);
    }
  }

  const options = found?.options ?? [];
  useEffect(() => {
    document.getElementById(`${list}-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [active, list]);

  if (!mounted) return null;

  let status = "";
  if (failed) {
    status = import.meta.env.DEV
      ? "Search works in the built site. Run pnpm build first."
      : "Search could not load. Check your connection and try again.";
  } else if (found) {
    const count = found.options.length;
    status = count ? `${count} ${count === 1 ? "result" : "results"}` : `No results for "${found.term}"`;
  }

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger className="flex grow items-center justify-between gap-3 rounded-[10px] border border-track bg-surface px-4 py-2.5 text-quiet">
        Search
        <kbd aria-hidden="true" className="rounded border border-line px-1.5 font-mono text-xs">
          {mac ? "⌘ K" : "Ctrl K"}
        </kbd>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/40" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed top-[10vh] left-1/2 z-50 flex max-h-[75vh] w-[min(640px,92vw)] -translate-x-1/2 flex-col gap-3 rounded-2xl border border-line bg-surface p-4"
        >
          <Dialog.Title className="sr-only">Search the docs</Dialog.Title>
          <input
            type="text"
            role="combobox"
            aria-label="Search the docs"
            aria-expanded={options.length > 0}
            aria-controls={list}
            aria-autocomplete="list"
            aria-activedescendant={options.length ? `${list}-${active}` : undefined}
            autoComplete="off"
            spellCheck={false}
            placeholder="Search the docs"
            value={term}
            onChange={(event) => void change(event.target.value)}
            onKeyDown={onKeyDown}
            className="w-full rounded-[10px] border border-track px-3.5 py-2.5"
          />
          <p role="status" className="m-0 text-sm text-quiet">
            {status}
          </p>
          <ul id={list} role="listbox" aria-label="Results" className="m-0 list-none overflow-y-auto p-0">
            {options.map((option, i) => (
              <li
                key={`${option.url}-${i}`}
                id={`${list}-${i}`}
                role="option"
                aria-selected={i === active}
                onClick={() => go(option)}
                onMouseMove={() => setActive(i)}
                className="cursor-pointer rounded-lg px-3 py-2 aria-selected:bg-page"
              >
                <span className="block font-semibold">
                  {option.page}
                  {option.title !== option.page && <span className="ml-2 font-normal text-quiet">{option.title}</span>}
                </span>
                {/* Pagefind escapes the page's text; the only markup in an excerpt is its <mark>. */}
                <span className="block text-sm text-body" dangerouslySetInnerHTML={{ __html: option.excerpt }} />
              </li>
            ))}
          </ul>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
