import { useInfiniteQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useContext, useState, type SubmitEvent } from "react";

import { AgentMark } from "../components/agent-mark";
import { AlertsSlot } from "../components/shell/alerts-slot";
import { SearchIcon } from "../components/shell/icons";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { agentName } from "../lib/agents";
import { dayLabel, formatClock, formatCount, formatDay, formatMoment } from "../lib/format";
import { describeError } from "../lib/problem";
import {
  MAX_QUERY,
  searchQuery,
  withChoice,
  withFilter,
  type ParsedQuery,
  type SearchResponse,
  type SearchResult,
} from "../lib/search";

function Snippet({ hit }: { hit: SearchResult["hits"][number] }) {
  return (
    <>
      {hit.snippet.map((segment, index) =>
        segment.match ? (
          <mark key={index} className="rounded-[3px] bg-match px-0.5 text-inherit">
            {segment.text}
          </mark>
        ) : (
          <span key={index}>{segment.text}</span>
        ),
      )}
    </>
  );
}

function speaker(role: string, session: SearchResult["session"]): string {
  if (role === "user") return "You";
  if (role === "tool") return "Tool";
  return agentName(session.agent) === session.agent ? session.agent_name : agentName(session.agent);
}

function ResultGroup({ result }: { result: SearchResult }) {
  const { session, hits } = result;
  const agent = speaker("assistant", session);
  const account = session.account_name ?? session.account_email;
  return (
    <article className="overflow-hidden rounded-panel border border-line bg-surface">
      <div className="flex flex-wrap items-center gap-x-[14px] gap-y-2 border-b border-rule px-[18px] py-[14px]">
        <AgentMark agent={session.agent} />
        <Link
          to="/sessions/$key"
          params={{ key: session.key }}
          className="font-semibold text-ink no-underline hover:underline"
        >
          {session.title ?? "Untitled session"}
        </Link>
        {session.archived && <Badge tone="neutral">Archived</Badge>}
        {result.title_match && <Badge tone="neutral">Title or folder</Badge>}
        <span className="text-[13px] text-quiet" title={formatMoment(session.updated_at)}>
          {[agent, account, dayLabel(session.updated_at)].filter((part) => part !== null && part !== "").join(", ")}
        </span>
        {result.match_count > 0 && (
          <span className="ml-auto text-[13px] text-quiet">
            {formatCount(result.match_count)} {result.match_count === 1 ? "match" : "matches"}
          </span>
        )}
      </div>
      {hits.map((hit) => (
        <Link
          key={hit.message_id}
          to="/sessions/$key"
          params={{ key: session.key }}
          search={{ m: hit.message_id }}
          className="block border-b border-rule px-[18px] py-3 text-ink no-underline last:border-b-0 hover:bg-hover"
        >
          <div className="mb-1 text-[12px] text-quiet">
            {speaker(hit.role, session)}, {formatClock(hit.timestamp)}
          </div>
          <div className="leading-[21px]">
            <Snippet hit={hit} />
          </div>
        </Link>
      ))}
    </article>
  );
}

const ROLES = [
  { value: "user", label: "You" },
  { value: "assistant", label: "Agent" },
  { value: "tool", label: "Tool output" },
] as const;

interface Option {
  value: string;
  label: string;
  count?: number;
  mark?: boolean;
  mono?: boolean;
}

function Choices({
  legend,
  options,
  chosen,
  onChange,
}: {
  legend: string;
  options: Option[];
  chosen: (value: string) => boolean;
  onChange: (value: string, ticked: boolean) => void;
}) {
  return (
    <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
      <legend className="mb-2 px-0.5 font-semibold">{legend}</legend>
      {options.map((option) => (
        <label key={option.value} className="flex items-center gap-[10px]">
          <input
            type="checkbox"
            checked={chosen(option.value)}
            onChange={(event) => {
              onChange(option.value, event.target.checked);
            }}
            className="my-[3px] mr-[3px] ml-1 size-4 accent-ink"
          />
          {option.mark === true && <AgentMark agent={option.value} />}
          <span className={option.mono === true ? "flex-1 font-mono text-code" : "flex-1"}>{option.label}</span>
          {option.count !== undefined && <span className="text-quiet">{formatCount(option.count)}</span>}
        </label>
      ))}
    </fieldset>
  );
}

/** The values on offer: what the results hold, then any the query names that they no longer hold. */
function offered(found: { value: string; count: number }[], named: string[]): { value: string; count?: number }[] {
  const have = new Set(found.map((f) => f.value));
  return [...found, ...named.filter((value) => !have.has(value)).map((value) => ({ value }))];
}

function NarrowResults({ response, onSearch }: { response: SearchResponse; onSearch: (q: string) => void }) {
  const { query, facets } = response;
  const agents = offered(facets.agents, query.agents);
  const projects = offered(facets.projects, query.projects);

  function pick(key: "agent" | "role", all: readonly string[], current: string[]) {
    return (value: string, ticked: boolean) => {
      // With no filter every choice counts as ticked: the choice the person made is applied to that.
      const now = current.length === 0 ? [...all] : current;
      onSearch(withChoice(query, key, all, ticked ? [...now, value] : now.filter((v) => v !== value)));
    };
  }

  return (
    <aside aria-label="Narrow results" className="flex max-w-[240px] flex-[1_1_200px] flex-col gap-[22px]">
      {agents.length > 0 && (
        <Choices
          legend="Agent"
          options={agents.map((a) => ({
            value: a.value,
            label: agentName(a.value),
            count: a.count,
            mark: true,
          }))}
          chosen={(value) => query.agents.length === 0 || query.agents.includes(value)}
          onChange={pick(
            "agent",
            agents.map((a) => a.value),
            query.agents,
          )}
        />
      )}
      {projects.length > 0 && (
        <Choices
          legend="Project"
          options={projects.map((p) => ({ value: p.value, label: p.value, count: p.count, mono: true }))}
          chosen={(value) => query.projects.includes(value)}
          onChange={(value, ticked) => {
            // Projects are opt-in, as the board draws them: tick one to narrow to it, untick the last to widen again.
            const now = ticked ? [...query.projects, value] : query.projects.filter((v) => v !== value);
            onSearch(withFilter(query, "project", now));
          }}
        />
      )}
      <Choices
        legend="Who said it"
        options={ROLES.map((role) => ({ value: role.value, label: role.label }))}
        chosen={(value) => query.roles.length === 0 || query.roles.includes(value)}
        onChange={pick(
          "role",
          ROLES.map((r) => r.value),
          query.roles,
        )}
      />
    </aside>
  );
}

/** "47 matches in 18 sessions", or just the sessions when no message matched (filters alone, or a title). */
function headline(response: SearchResponse): string {
  const sessions = `${formatCount(response.total)} ${response.total === 1 ? "session" : "sessions"}`;
  if (response.total === 0) return "No sessions";
  if (response.matches === 0) return sessions;
  return `${formatCount(response.matches)} ${response.matches === 1 ? "match" : "matches"} in ${sessions}`;
}

function order(query: ParsedQuery): string {
  const since = query.after === null ? "" : `since ${formatDay(`${query.after}T12:00:00`)}, `;
  return `${since}${query.terms.length > 0 ? "best matches first" : "newest first"}`;
}

interface SearchPageProps {
  q: string;
  onSearch: (q: string) => void;
}

/**
 * `/search?q=`: words, "exact phrases" and filters, with a search band of its own at the top, the choices that narrow
 * the results beside them, and the results grouped by session with the matches marked (SDD 7.4, 13.5).
 */
export function SearchPage({ q, onSearch }: SearchPageProps) {
  const alerts = useContext(AlertsSlot);
  const [draft, setDraft] = useState(q);
  const [seen, setSeen] = useState(q);
  // The box follows the address (a link, the back button, a ticked choice) without fighting what is being typed.
  if (seen !== q) {
    setSeen(q);
    setDraft(q);
  }
  const results = useInfiniteQuery(searchQuery(q));
  const first = results.data?.pages[0];
  const groups = results.data?.pages.flatMap((page) => page.results) ?? [];
  const typed = q.trim() !== "";

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    onSearch(draft.trim());
  }

  return (
    <>
      <form
        role="search"
        aria-label="Search sessions"
        onSubmit={submit}
        className="flex flex-wrap items-center gap-3 border-b border-line bg-surface px-8 py-[14px]"
      >
        <label className="box-content flex h-[42px] max-w-[640px] flex-[1_1_320px] items-center gap-2 rounded-button border-[1.5px] border-ink bg-surface px-3 text-quiet">
          <SearchIcon />
          <input
            id="search-box"
            type="search"
            aria-label="Search sessions"
            value={draft}
            maxLength={MAX_QUERY}
            autoComplete="off"
            spellCheck={false}
            onChange={(event) => {
              setDraft(event.target.value);
            }}
            className="min-w-0 flex-1 border-0 bg-transparent px-0.5 py-px text-ink outline-none"
          />
        </label>
        <span className="text-[13px] text-quiet">Tip: filter with agent:, account:, project:, after:</span>
      </form>

      <div className="empty:hidden w-full max-w-[1240px] px-8 pt-7">{alerts}</div>
      <div className="flex w-full max-w-[1240px] flex-wrap items-start gap-7 px-8 pt-7 pb-10">
        {first !== undefined && <NarrowResults response={first} onSearch={onSearch} />}
        <section aria-label="Results" className="flex min-w-0 flex-[999_1_520px] flex-col gap-4">
          <div className="flex flex-wrap items-baseline gap-3">
            <h1 className="font-display text-[28px] leading-[normal] font-semibold">
              {first === undefined ? "Search" : headline(first)}
            </h1>
            {first !== undefined && first.total > 0 && (
              <span className="text-[13px] text-quiet">{order(first.query)}</span>
            )}
          </div>

          {!typed && (
            <div className="text-quiet">
              <p>
                Search every session of every agent. Type words, put an exact phrase in quotes, or narrow with filters:
              </p>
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
                <li>
                  <code>role:user</code> only what you said (<code>assistant</code> or <code>tool</code> for the others)
                </li>
              </ul>
            </div>
          )}

          {results.isPending && typed && <Spinner label="Searching" />}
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
              {first.problems.length > 0 && (
                <div role="status" className="rounded-button border border-line bg-surface px-3 py-2">
                  <p className="font-medium">Part of the query was ignored:</p>
                  <ul className="list-disc pl-5">
                    {first.problems.map((problem) => (
                      <li key={problem}>{problem}</li>
                    ))}
                  </ul>
                </div>
              )}
              {groups.length === 0 && <p className="text-quiet">No session matches this search.</p>}
              {groups.map((result) => (
                <ResultGroup key={result.session.key} result={result} />
              ))}
              {results.hasNextPage && (
                <Button
                  size="viewer"
                  busy={results.isFetchingNextPage}
                  onClick={() => {
                    void results.fetchNextPage();
                  }}
                  className="self-start px-4!"
                >
                  Show {formatCount(first.total - groups.length)} more{" "}
                  {first.total - groups.length === 1 ? "session" : "sessions"}
                </Button>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}
