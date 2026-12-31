import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { violations } from "./test-axe";
import { authStatus, json, renderApp, STATUS, stubApi } from "./test-utils";

// Every screen of the app, open on realistic data, checked with axe; then the ways around the app with the keyboard
// alone (NFR-A11Y-01, SDD 13.6).

beforeEach(() => {
  // jsdom lays nothing out: every message would measure 0 high and all of them would count as in view.
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(150);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const NOW = new Date().toISOString();

const session = {
  key: "abc123",
  agent: "claude",
  agent_name: "Claude",
  profile_id: "claude:~/.claude",
  account_email: "me@example.com",
  account_name: "Work",
  title: "Fix the login bug",
  cwd: "/work/tether",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
  message_count: 4,
  size_bytes: 4096,
  est_tokens: 1500,
  models: ["claude-opus-5-5"],
  surfaces: ["cli"],
  started_in: "cli",
  archived: false,
  listed_in: [],
  history_profiles: [],
  live: false,
};

const message = (index: number, blocks: unknown[]) => ({
  id: `m${String(index)}`,
  parent_id: index === 0 ? null : `m${String(index - 1)}`,
  role: index % 2 === 0 ? "user" : "assistant",
  timestamp: "2026-12-10T10:00:00Z",
  model: index % 2 === 0 ? null : "claude-opus-5-5",
  surface: null,
  blocks,
  usage: null,
  other_branches: index === 1 ? 2 : 0,
});

const MESSAGES = [
  message(0, [{ type: "text", text: "Why does login fail?" }]),
  message(1, [
    { type: "thinking", text: "Look at the handler.", signed: false },
    { type: "text", text: "Let me look: **the limiter** is at fault." },
    { type: "tool_call", call_id: "c1", name: "Bash", input: { command: "ls" } },
  ]),
  message(2, [{ type: "tool_result", call_id: "c1", output: "a\nb", is_error: false }]),
  message(3, [{ type: "text", text: "Fixed." }]),
];

const column = (id: string, label: string, path: string) => ({
  id,
  label,
  path,
  agents: [],
  agent_names: [],
  profile_ids: [],
  scope: "global",
  project: null,
});

const account = (id: string, agent: string, name: string, root: string, title: string) => ({
  id,
  agent,
  agent_name: name,
  kind: "config-dir",
  root,
  title,
  email: null,
  org_name: null,
  display_name: null,
  account_uuid: null,
  org_uuid: null,
  agent_version: "1.0.0",
  writable: false,
  takes_sessions: false,
  sessions: 3,
});

const adapter = (id: string, name: string, profiles: number) => ({
  id,
  name,
  version: "1.0.0",
  tested_versions: ["1.0.0"],
  capabilities: ["sessions.read"],
  writable: false,
  takes_sessions: false,
  profiles,
  warnings: [],
});

const OPERATION = {
  id: "01KC0000000000000000000001",
  kind: "rename",
  title: "Rename a session",
  status: "applied",
  started_at: "2026-12-17T12:00:00Z",
  finished_at: "2026-12-17T12:00:01Z",
  undo_of: null,
  undoable: true,
  error: null,
  paths: ["/home/me/.claude/projects/p/s.jsonl"],
};

/** Every route the app can ask for, answered from one small, realistic world. */
function world(signedIn = true, setupRequired = false, extra: Record<string, () => Response> = {}) {
  stubApi({
    "/api/auth/status": () => authStatus(setupRequired, signedIn ? "yasser" : null),
    // A warning and the read-only badge, so the alert area and the top bar are checked too.
    "/api/system/status": () =>
      json({
        ...STATUS,
        read_only: true,
        warnings: [{ code: "adapter_failed", message: "The Codex adapter is off.", agent: "codex" }],
        adapters: [adapter("claude", "Claude", 1), adapter("codex", "Codex", 1), adapter("opencode", "OpenCode", 0)],
      }),
    "/api/sessions": () => json({ items: [session], total: 1, next_cursor: null }),
    "/api/operations": () => json({ operations: [OPERATION] }),
    "/api/sessions/facets": () =>
      json({
        agents: [{ value: "claude", count: 1, name: "Claude" }],
        accounts: [{ value: "me@example.com", count: 1, name: null }],
        projects: [{ value: "/work/tether", count: 1, name: null }],
        models: [{ value: "claude-opus-5-5", count: 1, name: null }],
        newest: "2026-12-10T10:00:00Z",
        shared: 0,
      }),
    "/api/sessions/abc123": () =>
      json({ ...session, listed_in: [], resume_command: "claude --resume abc123", sources: [], changes: [] }),
    "/api/sessions/abc123/messages": () =>
      json({ items: MESSAGES, total: 4, offset: 0, next_offset: null, prev_offset: null, focus: null }),
    "/api/search": () =>
      json({
        query: {
          terms: [{ text: "rate limit", phrase: true }],
          agents: ["claude"],
          accounts: [],
          projects: [],
          after: null,
          roles: [],
        },
        total: 1,
        matches: 1,
        facets: {
          agents: [{ value: "claude", count: 1 }],
          projects: [{ value: "tether", count: 1 }],
        },
        results: [
          {
            session,
            match_count: 1,
            hits: [
              {
                message_id: "m1",
                role: "assistant",
                timestamp: "2026-12-10T10:00:00Z",
                snippet: [
                  { text: "we hit the ", match: false },
                  { text: "rate limit", match: true },
                ],
              },
            ],
            title_match: false,
          },
        ],
        problems: [],
      }),
    "/api/sync": () => json({ places: [], groups: [] }),
    "/api/skills": () =>
      json({
        columns: [
          column("c1", "Claude · global", "/home/me/.claude/skills"),
          column("c2", "Codex · global", "/home/me/.codex/skills"),
        ],
        rows: [
          {
            name: "review",
            cells: {
              c1: { state: "differs", key: "k-review", detail: {} },
              c2: { state: "same", key: "k-review-2", detail: {} },
            },
          },
          {
            name: "deploy",
            cells: { c1: { state: "same", key: "k-deploy", detail: {} }, c2: { state: "absent", detail: {} } },
          },
        ],
      }),
    "/api/skills/k-review": () =>
      json({
        key: "k-review",
        name: "review",
        description: "Reviews a change.",
        agent: "claude",
        agent_name: "Claude",
        profile_id: "p",
        scope: "global",
        project: null,
        path: "/home/me/.claude/skills/review",
        content_hash: "abc",
        exists: true,
        tree: [
          { path: "SKILL.md", kind: "file", size: 2048 },
          { path: "scripts", kind: "dir", size: null },
          { path: "scripts/check.sh", kind: "file", size: 120 },
        ],
        tree_truncated: false,
        skill_md: "---\nname: review\n---\n# Review\n\nRead the **diff** first.",
      }),
    "/api/mcp": () =>
      json({
        columns: [
          column("m1", "Claude · global", "/home/me/.claude.json"),
          column("m2", "Cursor · global", "/home/me/.cursor/mcp.json"),
        ],
        rows: [
          {
            name: "github",
            cells: {
              m1: { state: "same", key: "s-github", detail: { transport: "stdio", enabled: true } },
              m2: { state: "differs", key: "s-github-2", detail: { transport: "http", enabled: false } },
            },
          },
        ],
      }),
    "/api/mcp/s-github": () =>
      json({
        key: "s-github",
        name: "github",
        agent: "claude",
        agent_name: "Claude",
        profile_id: "p",
        scope: "global",
        project: null,
        source: "/home/me/.claude.json",
        transport: "stdio",
        enabled: true,
        command: "npx",
        args: ["-y", "@mcp/github", "--token", "••••wxyz"],
        url: "https://api.example.com/mcp?key=••••9f2a",
        env: { GITHUB_TOKEN: "••••efgh", REGION: "eu" },
        headers: { Authorization: "••••9876" },
        extra_keys: ["timeout"],
      }),
    "/api/accounts": () =>
      json({
        accounts: [
          account("p-claude", "claude", "Claude", "/home/me/.claude", "Work"),
          account("p-codex", "codex", "Codex", "/home/me/.codex", "Account1"),
        ],
      }),
    "/api/auth/account": () =>
      json({ username: "yasser", created_at: "2026-12-10T09:00:00Z", password_changed_at: "2026-12-12T09:00:00Z" }),
    "/api/auth/sessions": () =>
      json([
        {
          id: "s-me",
          created_at: NOW,
          last_seen_at: NOW,
          expires_at: NOW,
          user_agent: "Mozilla/5.0 Firefox/140.0",
          client_addr: "127.0.0.1",
          current: true,
        },
      ]),
    ...extra,
  });
}

/** One screen: where it is, and what shows when its data has arrived. */
const SCREENS: { name: string; path: string; ready: () => Promise<unknown> }[] = [
  { name: "sessions", path: "/", ready: () => screen.findByRole("link", { name: "Fix the login bug" }) },
  { name: "the session viewer", path: "/sessions/abc123", ready: () => screen.findByText("Fixed.") },
  { name: "search", path: "/search?q=%22rate%20limit%22", ready: () => screen.findByText("rate limit") },
  { name: "the skills matrix", path: "/skills", ready: () => screen.findByRole("table") },
  { name: "a skill", path: "/skills/review?place=c1", ready: () => screen.findByText("diff") },
  { name: "the MCP matrix", path: "/mcp", ready: () => screen.findByRole("table") },
  { name: "an MCP server", path: "/mcp/github?place=m1", ready: () => screen.findByText("GITHUB_TOKEN") },
  { name: "accounts", path: "/accounts", ready: () => screen.findByRole("heading", { level: 2, name: /^Claude/ }) },
  { name: "settings", path: "/settings", ready: () => screen.findByRole("table", { name: "Active sign-ins" }) },
  {
    name: "welcome",
    path: "/welcome",
    ready: async () => {
      await screen.findByRole("heading", { level: 1, name: /^Found/ });
      return screen.findByRole("heading", { level: 2, name: "Your accounts" });
    },
  },
  {
    name: "history",
    path: "/history",
    ready: () => screen.findByRole("table", { name: "All changes" }),
  },
];

describe("every screen, checked with axe", () => {
  it.each(SCREENS)("$name has no violations", async ({ path, ready }) => {
    world();
    renderApp(path);
    await ready();
    expect(await violations()).toEqual([]);
  });

  it("the sessions list while some are being picked has no violations", async () => {
    world();
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Select sessions" }));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Select Fix the login bug" }));
    await screen.findByText("1 session selected");
    expect(await violations()).toEqual([]);
  });

  it("settings, on its second tab, has no violations", async () => {
    world();
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("tab", { name: "Profiles and paths" }));
    await screen.findByRole("table", { name: "Profiles and their folders" });
    expect(await violations()).toEqual([]);
  });

  it("an MCP server with a secret shown, and its JSON view, have no violations", async () => {
    world(true, false, { "POST /api/mcp/reveal": () => json({ value: "clear-token" }) });
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    await screen.findByText("clear-token");
    expect(await violations()).toEqual([]);
    await userEvent.click(screen.getByRole("tab", { name: "JSON" }));
    expect(await violations()).toEqual([]);
  });

  it("the sign-in screen has no violations", async () => {
    world(false);
    renderApp("/login");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(await violations()).toEqual([]);
  });

  it("the setup screen has no violations", async () => {
    world(false, true);
    renderApp("/setup");
    await screen.findByRole("heading", { name: "Create the admin account" });
    expect(await violations()).toEqual([]);
  });

  it("the command palette, open, has no violations", async () => {
    world();
    renderApp("/");
    await screen.findByRole("link", { name: "Fix the login bug" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await screen.findByRole("dialog", { name: "Go to" });
    expect(await violations()).toEqual([]);
  });

  it("the sign-out-everywhere dialog has no violations", async () => {
    world();
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("button", { name: "Sign out everywhere" }));
    await screen.findByRole("dialog", { name: "Sign out everywhere?" });
    expect(await violations()).toEqual([]);
  });

  it("the account menu, open, has no violations", async () => {
    world();
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: /signed in as yasser/ }));
    await screen.findByRole("menu");
    expect(await violations()).toEqual([]);
  });
});

describe("the keyboard alone", () => {
  it("reaches every link of the navigation rail with Tab, in order, and Enter opens the screen", async () => {
    world();
    const { router } = renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const links = within(nav).getAllByRole("link");
    const reached: Element[] = [];
    for (let presses = 0; presses < 40 && reached.length < links.length; presses += 1) {
      await userEvent.tab();
      const active = document.activeElement;
      if (active !== null && links.includes(active as HTMLAnchorElement) && !reached.includes(active))
        reached.push(active);
    }
    expect(reached).toEqual(links);
    const accounts = within(nav).getByRole("link", { name: "Accounts" });
    accounts.focus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/accounts");
    });
  });

  it.each([
    ["Sessions", "/"],
    ["Search", "/search"],
    ["Skills", "/skills"],
    ["MCP servers", "/mcp"],
    ["Accounts", "/accounts"],
    ["History", "/history"],
    ["Settings", "/settings"],
    ["Welcome", "/welcome"],
  ])("the command palette goes to %s with the keyboard only", async (label, path) => {
    world();
    // Start somewhere else, so arriving is a change.
    const { router } = renderApp(path === "/history" ? "/accounts" : "/history");
    await screen.findByRole("navigation", { name: "Main" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.keyboard(label);
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(path);
    });
  });

  it("keeps focus inside the sign-out dialog while Tab and Shift+Tab are pressed, and gives it back on Escape", async () => {
    world();
    renderApp("/settings");
    const opener = await screen.findByRole("button", { name: "Sign out everywhere" });
    await userEvent.click(opener);
    const dialog = await screen.findByRole("dialog", { name: "Sign out everywhere?" });
    for (let presses = 0; presses < 6; presses += 1) {
      await userEvent.tab();
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }
    for (let presses = 0; presses < 4; presses += 1) {
      await userEvent.tab({ shift: true });
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(opener).toHaveFocus();
  });

  it("keeps focus inside the command palette", async () => {
    world();
    renderApp("/");
    await screen.findByRole("navigation", { name: "Main" });
    await userEvent.keyboard("{Control>}k{/Control}");
    const dialog = await screen.findByRole("dialog", { name: "Go to" });
    for (let presses = 0; presses < 5; presses += 1) {
      await userEvent.tab();
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }
  });
});
