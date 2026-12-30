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
  account_email: "me@example.com",
  account_name: null,
  title,
  cwd: "/work/tether",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
  message_count: 12,
  size_bytes: 2048,
  preview: null,
  est_tokens: null,
  models: [],
  surfaces: ["cli"],
  started_in: "cli",
  archived: false,
  listed_in: [],
  history_profiles: [],
  live: false,
});

const hit = (id: string, role = "assistant") => ({
  message_id: id,
  role,
  timestamp: "2026-12-10T09:12:00Z",
  snippet: [
    { text: "we hit the ", match: false },
    { text: "rate limit", match: true },
    { text: " again", match: false },
  ],
});

const QUERY = { terms: [], agents: [], accounts: [], projects: [], after: null, roles: [] };
const FACETS = {
  agents: [
    { value: "claude", count: 31 },
    { value: "codex", count: 12 },
    { value: "cursor", count: 4 },
  ],
  projects: [
    { value: "billing-api", count: 29 },
    { value: "gateway", count: 14 },
  ],
};

const CHOICES = {
  agents: [
    { value: "claude", name: "Claude", count: 39 },
    { value: "codex", name: "Codex", count: 5 },
  ],
  accounts: [{ value: "work@x.com", name: "Work", count: 26 }],
  projects: [{ value: "my repo", name: null, count: 1 }],
};

const found = (key: string, title: string, extra: Record<string, unknown> = {}) => ({
  session: session(key, title),
  hits: [hit("m7")],
  title_match: false,
  match_count: 1,
  ...extra,
});

function response(extra: Record<string, unknown> = {}) {
  return json({
    query: { ...QUERY, terms: [{ text: "rate limit", phrase: true }] },
    total: 1,
    matches: 1,
    facets: FACETS,
    results: [found("s1", "Fix the limiter")],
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
    "/api/search/filters": () => json(CHOICES),
    "/api/search": (request) => {
      const params = new URL(request.url).searchParams;
      calls.push(params);
      return search(params);
    },
  });
  return calls;
}

const open = (q: string) => `/search?q=${encodeURIComponent(q)}`;
const narrow = () => screen.findByRole("complementary", { name: "Narrow results" });

describe("the search page", () => {
  it("explains the query language when there is no query, and asks nothing", async () => {
    const calls = server(() => response());
    renderApp("/search");
    expect(await screen.findByText(/Search every session of every agent/)).toBeInTheDocument();
    expect(screen.getByText("agent:codex")).toBeInTheDocument();
    expect(screen.getByText("after:2026-11-01")).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("has its own search band with the tip about filters, instead of the shell's top bar", async () => {
    server(() => response());
    renderApp("/search");
    expect(await screen.findByText("Tip: filter with agent:, account:, project:, after:")).toBeInTheDocument();
    expect(screen.getAllByRole("combobox")).toHaveLength(1);
  });

  it("shows a phrase result grouped by session, with the matched words marked", async () => {
    server(() => response());
    renderApp(open('"rate limit"'));
    const group = await screen.findByRole("article");
    expect(within(group).getByRole("link", { name: "Fix the limiter" })).toHaveAttribute("href", "/sessions/s1");
    const marked = within(group).getByText("rate limit");
    expect(marked.tagName).toBe("MARK");
    expect(within(group).getByText(/we hit the/)).toBeInTheDocument();
  });

  it("counts the matches and the sessions in the title, and says what the order is", async () => {
    server(() =>
      response({
        total: 18,
        matches: 47,
        query: { ...QUERY, terms: [{ text: "token", phrase: false }], after: "2026-11-01" },
      }),
    );
    renderApp(open("token after:2026-11-01"));
    expect(await screen.findByRole("heading", { level: 1, name: "47 matches in 18 sessions" })).toBeInTheDocument();
    expect(screen.getByText("since Nov 1, best matches first")).toBeInTheDocument();
  });

  it("writes one match in one session in the singular, and a search by filters alone as sessions", async () => {
    server((params) =>
      params.get("q") === "agent:codex"
        ? response({
            total: 3,
            matches: 0,
            query: { ...QUERY, agents: ["codex"] },
            results: [found("s1", "One", { hits: [], match_count: 0 })],
          })
        : response(),
    );
    const { router } = renderApp(open('"rate limit"'));
    expect(await screen.findByRole("heading", { level: 1, name: "1 match in 1 session" })).toBeInTheDocument();
    expect(screen.getByText("best matches first")).toBeInTheDocument();
    await router.navigate({ to: "/search", search: { q: "agent:codex" } });
    expect(await screen.findByRole("heading", { level: 1, name: "3 sessions" })).toBeInTheDocument();
    expect(screen.queryByText(/best matches first/)).not.toBeInTheDocument();
  });

  it("says how many messages of a session match, and who said each one shown, and when", async () => {
    server(() =>
      response({
        results: [
          found("s1", "Fix the limiter", {
            match_count: 9,
            hits: [hit("m1", "user"), hit("m2", "assistant"), hit("m3", "tool")],
          }),
        ],
      }),
    );
    renderApp(open("limit"));
    const group = await screen.findByRole("article");
    expect(within(group).getByText("9 matches")).toBeInTheDocument();
    expect(within(group).getByText(/^You, \d\d:\d\d$/)).toBeInTheDocument();
    expect(within(group).getByText(/^Claude, \d\d:\d\d$/)).toBeInTheDocument();
    expect(within(group).getByText(/^Tool, \d\d:\d\d$/)).toBeInTheDocument();
  });

  it("writes the session's facts as agent, account and day", async () => {
    server(() =>
      response({
        results: [
          found("s1", "Fix the limiter", {
            session: {
              ...session("s1", "Fix the limiter"),
              account_name: "Work (Max)",
              updated_at: "2026-12-10T10:00:00Z",
            },
          }),
        ],
      }),
    );
    renderApp(open("limit"));
    expect(await screen.findByText(/^Claude, Work \(Max\), (Dec 10|today|yesterday)/)).toBeInTheDocument();
  });

  it("asks the server for the query as typed, 50 at a time", async () => {
    const calls = server(() => response());
    renderApp(open('"rate limit" agent:claude'));
    await screen.findByRole("article");
    expect(Object.fromEntries(nth(calls, 0))).toEqual({ q: '"rate limit" agent:claude', limit: "50", offset: "0" });
  });

  it("opens the session at the message when a hit is chosen", async () => {
    server(() => response());
    renderApp(open('"rate limit"'));
    const link = await screen.findByRole("link", { name: /rate limit/ });
    expect(link).toHaveAttribute("href", expect.stringContaining("/sessions/s1"));
    expect(link.getAttribute("href")).toContain("m=m7");
  });

  it("still finds a session archived in its agent, and says so", async () => {
    const old = found("s3", "Old work");
    server(() =>
      response({ results: [{ ...old, session: { ...old.session, archived: true } }, found("s1", "New work")] }),
    );
    renderApp(open("limit"));
    const results = await screen.findAllByRole("article");
    expect(within(nth(results, 0)).getByText("Archived")).toBeInTheDocument();
    expect(within(nth(results, 1)).queryByText("Archived")).not.toBeInTheDocument();
  });

  it("says when a session was found by its title or folder", async () => {
    server(() => response({ results: [found("s2", "Billing work", { hits: [], title_match: true, match_count: 0 })] }));
    renderApp(open("billing"));
    expect(await screen.findByText("Title or folder")).toBeInTheDocument();
  });

  it("shows the parts of the query that were ignored", async () => {
    server(() => response({ problems: ["after: expects a date like 2026-11-01, not 'yesterday'"] }));
    renderApp(open("limit after:yesterday"));
    expect(await screen.findByText("Part of the query was ignored:")).toBeInTheDocument();
    expect(screen.getByText(/after: expects a date/)).toBeInTheDocument();
  });

  it("searches from the box with Enter, trimming the query, and puts it in the address", async () => {
    const calls = server(() => response());
    const { router } = renderApp("/search");
    const box = await screen.findByRole("combobox", { name: "Search sessions" });
    await userEvent.type(box, "  retry budget  {Enter}");
    await waitFor(() => {
      expect(calls.at(-1)?.get("q")).toBe("retry budget");
    });
    expect(router.state.location.search).toMatchObject({ q: "retry budget" });
  });

  it("limits the query to what the server accepts", async () => {
    server(() => response());
    renderApp("/search");
    expect(await screen.findByRole("combobox", { name: "Search sessions" })).toHaveAttribute("maxlength", "500");
  });

  it("says so when nothing matches, and offers no narrowing", async () => {
    server(() => response({ total: 0, matches: 0, results: [], facets: { agents: [], projects: [] } }));
    renderApp(open("nothing here"));
    expect(await screen.findByText("No session matches this search.")).toBeInTheDocument();
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Agent" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Project" })).not.toBeInTheDocument();
  });

  it("shows more sessions by offset, until all are shown", async () => {
    const calls = server((params) => {
      const offset = Number(params.get("offset"));
      const results = Array.from({ length: offset === 0 ? 50 : 5 }, (_, i) =>
        found(`s${String(offset + i)}`, `Session ${String(offset + i)}`),
      );
      return response({ total: 55, matches: 55, results });
    });
    renderApp(open("limit"));
    await screen.findByRole("link", { name: "Session 49" });
    await userEvent.click(screen.getByRole("button", { name: "Show 5 more sessions" }));
    expect(await screen.findByRole("link", { name: "Session 54" })).toBeInTheDocument();
    expect(calls.map((p) => p.get("offset"))).toEqual(["0", "50"]);
    expect(screen.queryByRole("button", { name: /more sessions/ })).not.toBeInTheDocument();
  });

  it("says what went wrong and tries again", async () => {
    let fail = true;
    server(() => (fail ? json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) : response()));
    renderApp(open("limit"));
    expect(await screen.findByRole("alert")).toHaveTextContent("The index is busy.");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("article")).toBeInTheDocument();
  });

  it("is in the navigation rail", async () => {
    server(() => response());
    renderApp("/search");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Search" })).toHaveAttribute("aria-current", "page");
  });
});

describe("narrowing the results", () => {
  it("offers the agents with their logos and counts, every one ticked while nothing narrows", async () => {
    server(() => response({ query: { ...QUERY, terms: [{ text: "limit", phrase: false }] } }));
    renderApp(open("limit"));
    const agents = within(await screen.findByRole("group", { name: "Agent" }));
    const boxes = agents.getAllByRole("checkbox");
    expect(boxes.map((box) => (box as HTMLInputElement).checked)).toEqual([true, true, true]);
    expect(agents.getByRole("checkbox", { name: /^Claude.*31/ })).toBeChecked();
    expect(agents.getByRole("checkbox", { name: /^Codex.*12/ })).toBeChecked();
    expect((await narrow()).querySelectorAll("img").length).toBeGreaterThan(0);
  });

  it("unticking Codex searches again without agent:codex", async () => {
    const calls = server((params) =>
      response({
        query: {
          ...QUERY,
          terms: [{ text: "limit", phrase: false }],
          agents: params.get("q")?.includes("agent:codex") ? ["claude", "codex"] : ["claude"],
        },
      }),
    );
    const { router } = renderApp(open("limit agent:claude agent:codex"));
    const agents = within(await screen.findByRole("group", { name: "Agent" }));
    expect(agents.getByRole("checkbox", { name: /^Cursor/ })).not.toBeChecked();
    await userEvent.click(agents.getByRole("checkbox", { name: /^Codex/ }));
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "limit agent:claude" });
    });
    await waitFor(() => {
      expect(calls.at(-1)?.get("q")).toBe("limit agent:claude");
    });
    expect(screen.getByRole("combobox", { name: "Search sessions" })).toHaveValue("limit agent:claude");
  });

  it("unticking one agent with no filter keeps the others, and the other agents stay on offer", async () => {
    server(() => response({ query: { ...QUERY, terms: [{ text: "limit", phrase: false }] } }));
    const { router } = renderApp(open("limit"));
    const agents = within(await screen.findByRole("group", { name: "Agent" }));
    await userEvent.click(agents.getByRole("checkbox", { name: /^Codex/ }));
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "limit agent:claude agent:cursor" });
    });
  });

  it("offers the projects in mono type, none ticked until one narrows the results", async () => {
    server(() => response({ query: { ...QUERY, terms: [{ text: "limit", phrase: false }] } }));
    const { router } = renderApp(open("limit"));
    const projects = within(await screen.findByRole("group", { name: "Project" }));
    expect(projects.getAllByRole("checkbox").map((box) => (box as HTMLInputElement).checked)).toEqual([false, false]);
    expect(projects.getByText("gateway")).toHaveClass("font-mono");
    await userEvent.click(projects.getByRole("checkbox", { name: /gateway/ }));
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "limit project:gateway" });
    });
  });

  it("unticking a project removes its filter", async () => {
    server(() =>
      response({
        query: { ...QUERY, terms: [{ text: "limit", phrase: false }], projects: ["gateway", "billing-api"] },
      }),
    );
    const { router } = renderApp(open("limit project:gateway project:billing-api"));
    const projects = within(await screen.findByRole("group", { name: "Project" }));
    await userEvent.click(projects.getByRole("checkbox", { name: /gateway/ }));
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "limit project:billing-api" });
    });
  });

  it("asks whose words to look in: You, Agent and Tool output, adding role:tool when Tool output is ticked", async () => {
    server(() => response({ query: { ...QUERY, terms: [{ text: "limit", phrase: false }], roles: ["user"] } }));
    const { router } = renderApp(open("limit role:user"));
    const who = within(await screen.findByRole("group", { name: "Who said it" }));
    expect(who.getByRole("checkbox", { name: "You" })).toBeChecked();
    expect(who.getByRole("checkbox", { name: "Agent" })).not.toBeChecked();
    expect(who.getByRole("checkbox", { name: "Tool output" })).not.toBeChecked();
    await userEvent.click(who.getByRole("checkbox", { name: "Tool output" }));
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "limit role:user role:tool" });
    });
  });

  it("keeps an agent that the filter names but the results no longer hold", async () => {
    server(() => response({ query: { ...QUERY, terms: [{ text: "limit", phrase: false }], agents: ["opencode"] } }));
    renderApp(open("limit agent:opencode"));
    const agents = within(await screen.findByRole("group", { name: "Agent" }));
    expect(agents.getByRole("checkbox", { name: /OpenCode/ })).toBeChecked();
  });

  it("has no filter chips: the filters are in the box", async () => {
    server(() => response({ query: { ...QUERY, terms: [{ text: "limit", phrase: false }], agents: ["claude"] } }));
    renderApp(open("limit agent:claude"));
    await screen.findByRole("article");
    expect(screen.queryByRole("list", { name: "Filters in the query" })).not.toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Search sessions" })).toHaveValue("limit agent:claude");
  });
});

describe("the suggestions of the search box", () => {
  const box = () => screen.findByRole("combobox", { name: "Search sessions" });
  const names = () => screen.getAllByRole("option").map((option) => option.textContent);

  it("lists a filter's values once its colon is typed, with names and counts, and narrows them", async () => {
    server(() => response());
    renderApp("/search");
    expect(await box()).toHaveAttribute("aria-expanded", "false");
    await userEvent.type(await box(), "agent:");
    expect(await screen.findByRole("listbox", { name: "Suggestions" })).toBeInTheDocument();
    expect(await box()).toHaveAttribute("aria-expanded", "true");
    expect(names()).toEqual(["claude39 sessions", "codex5 sessions"]);
    await userEvent.type(await box(), "co");
    expect(names()).toEqual(["codex5 sessions"]);
    await userEvent.type(await box(), "zz");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("searches as soon as one is clicked, and goes on from there", async () => {
    const calls = server(() => response());
    const { router } = renderApp("/search");
    await userEvent.type(await box(), "limit project:");
    await userEvent.click(await screen.findByRole("option", { name: /^my repo/ }));
    expect(await box()).toHaveFocus();
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: 'limit project:"my repo"' });
    });
    expect(calls.at(-1)?.get("q")).toBe('limit project:"my repo"');
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await userEvent.keyboard("retry{Enter}");
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: 'limit project:"my repo" retry' });
    });
  });

  it("is worked with the arrow keys and Enter", async () => {
    server(() => response());
    const { router } = renderApp("/search");
    await userEvent.type(await box(), "agent:");
    await screen.findByRole("listbox");
    expect(await box(), "nothing is chosen for the person").not.toHaveAttribute("aria-activedescendant");
    await userEvent.keyboard("{ArrowDown}{ArrowDown}");
    const second = screen.getByRole("option", { selected: true });
    expect(second).toHaveTextContent("codex");
    expect(await box()).toHaveAttribute("aria-activedescendant", second.id);
    await userEvent.keyboard("{ArrowDown}");
    expect(screen.getByRole("option", { selected: true })).toHaveTextContent("claude");
    await userEvent.keyboard("{ArrowUp}{Enter}");
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "agent:codex" });
    });
  });

  it("searches what was typed on Enter when none is chosen", async () => {
    server(() => response());
    const { router } = renderApp("/search");
    await userEvent.type(await box(), "project:my");
    await screen.findByRole("listbox");
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "project:my" });
    });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("closes on Escape without losing the text, and when the box is left", async () => {
    server(() => response());
    renderApp("/search");
    await userEvent.type(await box(), "agent:");
    await screen.findByRole("listbox");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(await box()).toHaveValue("agent:");
    await userEvent.keyboard("{ArrowDown}");
    expect(await screen.findByRole("listbox")).toBeInTheDocument();
    await userEvent.tab();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("offers the filters when the empty box is clicked, then the values of the one chosen", async () => {
    const calls = server(() => response());
    renderApp("/search");
    await userEvent.click(await box());
    expect(names().map((name) => name.split(":")[0])).toEqual(["agent", "account", "project", "after", "role"]);
    await userEvent.click(screen.getByRole("option", { name: /^account:/ }));
    expect(await box()).toHaveValue("account:");
    expect(await screen.findByRole("option", { name: /^work@x\.com/ })).toHaveTextContent("Work");
    expect(calls, "a filter with no value is not searched").toEqual([]);
  });

  it("still searches when the values cannot be read", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
      "/api/search/filters": () => json({ code: "INTERNAL", detail: "no" }, 500),
      "/api/search": () => response(),
    });
    renderApp("/search");
    await userEvent.type(await box(), "agent:codex{Enter}");
    expect(await screen.findByRole("article")).toBeInTheDocument();
  });
});
