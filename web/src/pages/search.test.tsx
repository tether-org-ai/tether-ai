import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

const session = (key: string, title: string) => ({
  key,
  agent: "claude",
  agent_name: "Claude",
  profile_id: "claude:~/.claude",
  profile_label: null,
  account_email: "me@example.com",
  account_name: null,
  title,
  cwd: "/work/tether",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
  message_count: 12,
  size_bytes: 2048,
  est_tokens: null,
  models: [],
  surfaces: ["cli"],
  started_in: "cli",
  archived: false,
  listed_in: [],
  live: false,
});

const hit = (id: string, role = "assistant") => ({
  message_id: id,
  role,
  timestamp: "2026-12-10T10:00:00Z",
  snippet: [
    { text: "we hit the ", match: false },
    { text: "rate limit", match: true },
    { text: " again", match: false },
  ],
});

const QUERY = { terms: [], agents: [], accounts: [], projects: [], after: null, roles: [] };

function response(extra: Record<string, unknown> = {}) {
  return json({
    query: { ...QUERY, terms: [{ text: "rate limit", phrase: true }] },
    total: 1,
    results: [{ session: session("s1", "Fix the limiter"), hits: [hit("m7")], title_match: false }],
    problems: [],
    ...extra,
  });
}

function server(search: (params: URLSearchParams) => Response | Promise<Response>) {
  const calls: URLSearchParams[] = [];
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "/api/search": (request) => {
      const params = new URL(request.url).searchParams;
      calls.push(params);
      return search(params);
    },
  });
  return calls;
}

const open = (q: string) => `/search?q=${encodeURIComponent(q)}`;

describe("the search page", () => {
  it("explains the query language when there is no query, and asks nothing", async () => {
    const calls = server(() => response());
    renderApp("/search");
    expect(await screen.findByRole("heading", { name: "Search" })).toBeInTheDocument();
    expect(screen.getByText("agent:codex")).toBeInTheDocument();
    expect(screen.getByText("after:2026-11-01")).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("shows a phrase result grouped by session, with the matched words marked", async () => {
    server(() => response());
    renderApp(open('"rate limit"'));
    const results = await screen.findByRole("list", { name: "Results" });
    const group = nth(within(results).getAllByRole("listitem"), 0);
    expect(within(group).getByRole("link", { name: "Fix the limiter" })).toHaveAttribute("href", "/sessions/s1");
    const marked = within(group).getByText("rate limit");
    expect(marked.tagName).toBe("MARK");
    expect(within(group).getByText(/we hit the/)).toBeInTheDocument();
    expect(screen.getByText("1 session matches")).toBeInTheDocument();
  });

  it("asks the server for the query as typed, 50 at a time", async () => {
    const calls = server(() => response());
    renderApp(open('"rate limit" agent:claude'));
    await screen.findByRole("list", { name: "Results" });
    expect(Object.fromEntries(nth(calls, 0))).toEqual({ q: '"rate limit" agent:claude', limit: "50", offset: "0" });
  });

  it("opens the session at the message when a hit is chosen", async () => {
    server(() => response());
    renderApp(open('"rate limit"'));
    const link = await screen.findByRole("link", { name: /rate limit/ });
    expect(link).toHaveAttribute("href", expect.stringContaining("/sessions/s1"));
    expect(link.getAttribute("href")).toContain("m=m7");
  });

  it("says when a session was found by its title or folder", async () => {
    server(() => response({ results: [{ session: session("s2", "Billing work"), hits: [], title_match: true }] }));
    renderApp(open("billing"));
    expect(await screen.findByText("Title or folder")).toBeInTheDocument();
  });

  it("shows the query's filters as chips, and removing one searches again without it", async () => {
    const calls = server((params) =>
      response({
        query: {
          terms: [{ text: "limit", phrase: false }],
          agents: params.get("q")?.includes("agent:claude") ? ["claude"] : [],
          accounts: [],
          projects: ["my repo"],
          after: "2026-11-01",
          roles: [],
        },
      }),
    );
    const { router } = renderApp(open('limit agent:claude project:"my repo" after:2026-11-01'));
    const chips = await screen.findByRole("list", { name: "Filters in the query" });
    expect(
      within(chips)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["agent:claude", "project:my repo", "after:2026-11-01"]);
    await userEvent.click(within(chips).getByRole("button", { name: "Remove the filter agent:claude" }));
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: 'limit project:"my repo" after:2026-11-01' });
    });
    await waitFor(() => {
      expect(calls.at(-1)?.get("q")).toBe('limit project:"my repo" after:2026-11-01');
    });
    expect(screen.getByRole("searchbox", { name: "Search sessions" })).toHaveValue(
      'limit project:"my repo" after:2026-11-01',
    );
  });

  it("shows the parts of the query that were ignored", async () => {
    server(() => response({ problems: ["after: expects a date like 2026-11-01, not 'yesterday'"] }));
    renderApp(open("limit after:yesterday"));
    expect(await screen.findByText("Part of the query was ignored:")).toBeInTheDocument();
    expect(screen.getByText(/after: expects a date/)).toBeInTheDocument();
  });

  it("searches from the box, trimming the query, and puts it in the address", async () => {
    const calls = server(() => response());
    const { router } = renderApp("/search");
    const box = await screen.findByRole("searchbox", { name: "Search sessions" });
    await userEvent.type(box, "  retry budget  ");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => {
      expect(calls.at(-1)?.get("q")).toBe("retry budget");
    });
    expect(router.state.location.search).toMatchObject({ q: "retry budget" });
  });

  it("limits the query to what the server accepts", async () => {
    server(() => response());
    renderApp("/search");
    expect(await screen.findByRole("searchbox", { name: "Search sessions" })).toHaveAttribute("maxlength", "500");
  });

  it("says so when nothing matches", async () => {
    server(() => response({ total: 0, results: [] }));
    renderApp(open("nothing here"));
    expect(await screen.findByText("No session matches this search.")).toBeInTheDocument();
    expect(screen.queryByText(/^\d+ sessions? match/)).not.toBeInTheDocument();
  });

  it("shows more results by offset, until all are shown", async () => {
    const calls = server((params) => {
      const offset = Number(params.get("offset"));
      const results = Array.from({ length: offset === 0 ? 50 : 5 }, (_, i) => ({
        session: session(`s${String(offset + i)}`, `Session ${String(offset + i)}`),
        hits: [hit(`m${String(i)}`)],
        title_match: false,
      }));
      return response({ total: 55, results });
    });
    renderApp(open("limit"));
    await screen.findByRole("link", { name: "Session 49" });
    expect(screen.getByText("55 sessions match")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show more" }));
    expect(await screen.findByRole("link", { name: "Session 54" })).toBeInTheDocument();
    expect(calls.map((p) => p.get("offset"))).toEqual(["0", "50"]);
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("says what went wrong and tries again", async () => {
    let fail = true;
    server(() => (fail ? json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) : response()));
    renderApp(open("limit"));
    expect(await screen.findByRole("alert")).toHaveTextContent("The index is busy.");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("list", { name: "Results" })).toBeInTheDocument();
  });

  it("is in the navigation rail", async () => {
    server(() => response());
    renderApp("/search");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Search" })).toHaveAttribute("aria-current", "page");
  });
});
