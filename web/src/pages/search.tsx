import { useInfiniteQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Search as SearchIcon, X } from "lucide-react";
import { useState, type SubmitEvent } from "react";

import { AgentMark } from "../components/agent-mark";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { agentName } from "../lib/agents";
import { formatCount, formatMoment, projectName, relativeTime } from "../lib/format";
import { describeError } from "../lib/problem";
import { buildQuery, filtersOf, MAX_QUERY, searchQuery, type Filter, type SearchResult } from "../lib/search";

function Snippet({ hit }: { hit: SearchResult["hits"][number] }) {
  return (
    <>
      {hit.snippet.map((segment, index) =>
        segment.match ? (
          <mark key={index} className="rounded bg-accent-soft px-0.5 text-text">
            {segment.text}
          </mark>
        ) : (
          <span key={index}>{segment.text}</span>
        ),
      )}
    </>
  );
}

function ResultGroup({ result }: { result: SearchResult }) {
  const { session, hits } = result;
  return (
    <li className="rounded-lg border border-border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <AgentMark agent={session.agent} />
        <Link
          to="/sessions/$key"
          params={{ key: session.key }}
          className="min-w-0 truncate font-medium hover:underline"
        >
          {session.title ?? "Untitled session"}
        </Link>
        {result.title_match && <Badge tone="neutral">Title or folder</Badge>}
        <span className="text-xs text-muted">
          {agentName(session.agent) === session.agent ? session.agent_name : agentName(session.agent)}
          {session.cwd !== null && ` · ${projectName(session.cwd)}`} ·{" "}
          <span title={formatMoment(session.updated_at)}>{relativeTime(session.updated_at)}</span>
        </span>
      </div>
      {hits.length > 0 && (
        <ul className="mt-3 flex flex-col gap-2">
          {hits.map((hit) => (
            <li key={hit.message_id}>
              <Link
                to="/sessions/$key"
                params={{ key: session.key }}
                search={{ m: hit.message_id }}
                className="block rounded-md px-2 py-1.5 text-sm hover:bg-surface-2"
              >
                <span className="mr-2 text-xs font-semibold text-muted uppercase">{hit.role}</span>
                <Snippet hit={hit} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function FilterChip({ filter, onRemove }: { filter: Filter; onRemove: () => void }) {
  const label = `${filter.key}:${filter.value}`;
  return (
    <li className="inline-flex items-center gap-1 rounded-full border border-border bg-surface-2 py-0.5 pr-1 pl-3 text-sm">
      <span>{label}</span>
      <button
        type="button"
        aria-label={`Remove the filter ${label}`}
        onClick={onRemove}
        className="rounded-full p-1 hover:bg-border"
      >
        <X aria-hidden="true" className="size-3.5" />
      </button>
    </li>
  );
}

interface SearchPageProps {
  q: string;
  onSearch: (q: string) => void;
}

/** `/search?q=`: words, "exact phrases" and filters, results grouped by session with the matches marked (SDD 7.4). */
export function SearchPage({ q, onSearch }: SearchPageProps) {
  const [draft, setDraft] = useState(q);
  const [seen, setSeen] = useState(q);
  // The box follows the address (a link, the back button, a removed chip) without fighting what is being typed.
  if (seen !== q) {
    setSeen(q);
    setDraft(q);
  }
  const results = useInfiniteQuery(searchQuery(q));
  const first = results.data?.pages[0];
  const groups = results.data?.pages.flatMap((page) => page.results) ?? [];
  const filters = first === undefined ? [] : filtersOf(first.query);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    onSearch(draft.trim());
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Search</h1>
      <form role="search" aria-label="Search sessions" onSubmit={submit} className="flex gap-2">
        <label className="sr-only" htmlFor="search-box">
          Search sessions
        </label>
        <input
          id="search-box"
          type="search"
          value={draft}
          maxLength={MAX_QUERY}
          placeholder='refresh token "rate limit" agent:codex'
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            setDraft(event.target.value);
          }}
          className="min-w-0 flex-1 rounded-md border border-border bg-surface px-3 py-2"
        />
        <Button type="submit" variant="primary">
          <SearchIcon aria-hidden="true" className="size-4" />
          Search
        </Button>
      </form>

      {q.trim() === "" && (
        <div className="text-sm text-muted">
          <p>Search every session of every agent. Type words, put an exact phrase in quotes, or narrow with filters:</p>
          <ul className="mt-2 list-disc pl-6">
            <li>
              <code>agent:codex</code> an agent
            </li>
            <li>
              <code>account:me@example.com</code> an account
            </li>
            <li>
              <code>project:billing</code> a folder
            </li>
            <li>
              <code>after:2026-11-01</code> last active on or after a day
            </li>
          </ul>
        </div>
      )}

      {results.isPending && q.trim() !== "" && <Spinner label="Searching" />}
      {results.isError && (
        <div role="alert" className="flex flex-col items-start gap-2 text-danger">
          <p>{describeError(results.error)}</p>
          <Button
            onClick={() => {
              void results.refetch();
            }}
          >
            Try again
          </Button>
        </div>
      )}

      {first !== undefined && (
        <>
          {filters.length > 0 && (
            <ul aria-label="Filters in the query" className="flex flex-wrap gap-2">
              {filters.map((filter) => (
                <FilterChip
                  key={`${filter.key}:${filter.value}`}
                  filter={filter}
                  onRemove={() => {
                    onSearch(buildQuery(first.query, filter));
                  }}
                />
              ))}
            </ul>
          )}
          {first.problems.length > 0 && (
            <div role="status" className="rounded-md border border-border bg-surface-2 px-3 py-2 text-sm">
              <p className="font-medium">Part of the query was ignored:</p>
              <ul className="list-disc pl-5">
                {first.problems.map((problem) => (
                  <li key={problem}>{problem}</li>
                ))}
              </ul>
            </div>
          )}
          {groups.length > 0 && (
            <p role="status" className="text-sm text-muted">
              {formatCount(first.total)} {first.total === 1 ? "session matches" : "sessions match"}
            </p>
          )}
          {groups.length === 0 ? (
            <p className="text-muted">No session matches this search.</p>
          ) : (
            <ul aria-label="Results" className="flex flex-col gap-3">
              {groups.map((result) => (
                <ResultGroup key={result.session.key} result={result} />
              ))}
            </ul>
          )}
          {results.hasNextPage && (
            <Button
              busy={results.isFetchingNextPage}
              onClick={() => {
                void results.fetchNextPage();
              }}
            >
              Show more
            </Button>
          )}
        </>
      )}
    </div>
  );
}
