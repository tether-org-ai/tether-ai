// The demo content of the design boards (docs/design/ui-design.html), as the API's own responses. The parity suite
// answers every /api request from here, so each screen shows the same sessions, accounts and matrices as its board.
// All of it is invented for the design: no real session, path, account or e-mail address.

import type { components } from "../src/api/schema";

type S = components["schemas"];

/** The clock of every parity run. Relative times on the boards ("12 min ago", "Yesterday") are counted from here. */
export const NOW = new Date("2026-12-16T15:00:00Z");
const ago = (minutes: number): string => new Date(NOW.getTime() - minutes * 60_000).toISOString();
const HOUR = 60;
const DAY = 24 * HOUR;

export const AUTH = { authenticated: true, setup_required: false, username: "admin" } satisfies S["AuthStatusBody"];
export const ACCOUNT = {
  username: "admin",
  created_at: ago(40 * DAY),
  password_changed_at: ago(40 * DAY),
} satisfies S["AccountBody"];

// --- agents, accounts and the status of the index ---------------------------------------------------------------------

interface Agent {
  id: string;
  name: string;
  version: string;
  count: number;
}

const AGENTS: Agent[] = [
  { id: "claude", name: "Claude", version: "2.1.200", count: 910 },
  { id: "codex", name: "Codex", version: "0.143", count: 374 },
  { id: "cursor", name: "Cursor", version: "1.9.3", count: 96 },
  { id: "cursor-cli", name: "Cursor CLI", version: "2.0.21", count: 12 },
  { id: "opencode", name: "OpenCode", version: "0.18.2", count: 41 },
  { id: "antigravity", name: "Antigravity", version: "2.39.0", count: 15 },
  { id: "antigravity-cli", name: "Antigravity CLI", version: "1.5.30", count: 8 },
  { id: "copilot-cli", name: "Copilot CLI", version: "1.0.103", count: 14 },
  { id: "copilot", name: "Copilot", version: "VS Code extension", count: 6 },
];

const UNREADABLE = "3 session(s) are listed but could not be read; they will be retried.";

export const STATUS = {
  version: "1.0.0",
  read_only: false,
  writes_enabled: false,
  adapters: AGENTS.map((a): S["AdapterStatus"] => ({
    id: a.id,
    name: a.name,
    version: a.version,
    tested_versions: [a.version],
    capabilities: ["read"],
    writable: true,
    profiles: a.id === "claude" ? 4 : 1,
    warnings: [],
  })),
  warnings: [{ code: "unreadable_sessions", message: UNREADABLE }],
  index: {
    sessions: 1476,
    profiles: 12,
    last_full_scan: ago(2),
    scan: null,
    watcher: "running",
    last_change: ago(2),
  },
} satisfies S["SystemStatus"];

const account = (
  id: string,
  agent: string,
  kind: string,
  title: string,
  email: string | null,
  root: string,
  sessions: number,
  writable: boolean,
  version: string | null = null,
  note: string | null = null,
): S["AccountOut"] => {
  const found = AGENTS.find((a) => a.id === agent);
  return {
    id,
    agent,
    agent_name: found?.name ?? agent,
    agent_version: version ?? found?.version ?? null,
    kind,
    title,
    email,
    display_name: note,
    org_name: null,
    account_uuid: null,
    org_uuid: null,
    root,
    sessions,
    writable,
    takes_sessions: writable,
  };
};

export const ACCOUNTS = {
  accounts: [
    account(
      "claude-work",
      "claude",
      "config-dir",
      "Work (Max)",
      "work@example.com",
      "~/.claude-work",
      412,
      true,
      "2.1.200",
      null,
    ),
    account(
      "claude-personal",
      "claude",
      "config-dir",
      "Personal",
      "me@example.com",
      "~/.claude",
      300,
      true,
      "2.1.200",
      null,
    ),
    account(
      "claude-desktop-work",
      "claude",
      "desktop-account",
      "Work (Max)",
      "work@example.com",
      "claude-code-sessions/1414a5d7…/147925c6…",
      120,
      true,
      "1.4.2",
      null,
    ),
    account(
      "claude-desktop-old",
      "claude",
      "desktop-account",
      "Old Pro account",
      "old@example.com",
      "claude-code-sessions/d0be69ba…/0b134591…",
      78,
      true,
      "1.4.2",
      null,
    ),
    account("codex", "codex", "config-dir", "Personal", null, "~/.codex", 374, false, "0.143", null),
    account("cursor", "cursor", "config-dir", "Personal", null, "~/.config/Cursor", 96, false, "1.9.3", null),
    account("cursor-cli", "cursor-cli", "config-dir", "Personal", null, "~/.grok", 12, false, "2.0.21", null),
    account(
      "opencode",
      "opencode",
      "config-dir",
      "Personal",
      null,
      "~/.local/share/opencode",
      41,
      false,
      "0.18.2",
      null,
    ),
    account(
      "antigravity",
      "antigravity",
      "config-dir",
      "Personal",
      null,
      "~/.gemini/antigravity",
      15,
      false,
      "2.39.0",
      "one Google sign-in at a time",
    ),
    account(
      "antigravity-cli",
      "antigravity-cli",
      "config-dir",
      "Personal",
      null,
      "~/.gemini/antigravity-cli",
      8,
      false,
      "1.5.30",
      "same Google sign-in as Antigravity",
    ),
    account(
      "copilot-cli",
      "copilot-cli",
      "config-dir",
      "Personal",
      null,
      "~/.copilot",
      14,
      false,
      "1.0.103",
      "GitHub account not shown yet",
    ),
    account(
      "copilot",
      "copilot",
      "config-dir",
      "Personal",
      null,
      "~/.config/Code",
      6,
      false,
      "VS Code extension",
      "GitHub account not shown yet",
    ),
  ],
} satisfies S["AccountList"];

// --- sessions ---------------------------------------------------------------------------------------------------------

const facet = (value: string, count: number, name: string | null = null): S["FacetValue"] => ({ value, count, name });

export const FACETS = {
  agents: AGENTS.map((a) => facet(a.id, a.count, a.name)),
  accounts: [facet("work", 532, "Work (Max)"), facet("personal", 800, "Personal"), facet("old", 78, "Old Pro account")],
  projects: [
    facet("~/code/billing-api", 340),
    facet("~/code/gateway", 210),
    facet("~/code/etl", 180),
    facet("~/research/churn", 160),
  ],
  models: [facet("claude-opus-4-6", 600), facet("gpt-5", 374)],
  newest: ago(1),
  shared: 1,
} satisfies S["FacetsBody"];

interface Row {
  title: string;
  first: string;
  agent: string;
  surface: string;
  account: string;
  project: string;
  tokens: number;
  minutes: number;
  live?: boolean;
}

const ROWS: Row[] = [
  {
    title: "Fix flaky OAuth refresh test",
    first: "The refresh-token test fails about one run in five on CI. Find out why.",
    agent: "claude",
    surface: "cli",
    account: "Work (Max)",
    project: "~/code/billing-api",
    tokens: 88_000,
    minutes: 12,
    live: true,
  },
  {
    title: "Migrate invoices table to UUID keys",
    first: "Write a migration that swaps integer ids for UUIDs without downtime.",
    agent: "codex",
    surface: "cli",
    account: "Personal",
    project: "~/code/billing-api",
    tokens: 41_000,
    minutes: HOUR,
  },
  {
    title: "Speed up the churn model feature step",
    first: "The groupby in features.py takes 9 minutes on the full table.",
    agent: "claude",
    surface: "cli",
    account: "Personal",
    project: "~/research/churn",
    tokens: 156_000,
    minutes: DAY,
  },
  {
    title: "Draft onboarding emails",
    first: "Three short emails for new workspace admins, friendly but brief.",
    agent: "claude",
    surface: "desktop",
    account: "Old Pro account",
    project: "~/notes",
    tokens: 9_000,
    minutes: DAY + 60,
  },
  {
    title: "Explain the rate limiter config",
    first: "Walk me through how the limits are loaded and where they apply.",
    agent: "copilot-cli",
    surface: "vscode",
    account: "Personal",
    project: "~/code/gateway",
    tokens: 17_000,
    minutes: 2 * HOUR,
  },
  {
    title: "Rename the helpers module",
    first: "Rename utils.py to helpers.py and fix every import.",
    agent: "copilot",
    surface: "vscode",
    account: "Personal",
    project: "~/code/etl",
    tokens: 8_000,
    minutes: 3 * DAY,
  },
  {
    title: "Dockerize the ETL worker",
    first: "Make a slim image for etl/worker.py and a compose file for local runs.",
    agent: "codex",
    surface: "cli",
    account: "Personal",
    project: "~/code/etl",
    tokens: 52_000,
    minutes: 2 * DAY,
  },
  {
    title: "Review PR 418: rate limiter",
    first: "Check the token bucket for race conditions under load.",
    agent: "claude",
    surface: "cli",
    account: "Work (Max)",
    project: "~/code/gateway",
    tokens: 22_000,
    minutes: 3 * DAY,
  },
  {
    title: "Plot retention cohorts",
    first: "Weekly cohorts since January, one line per signup month.",
    agent: "opencode",
    surface: "cli",
    account: "Work (Max)",
    project: "~/research/churn",
    tokens: 30_000,
    minutes: 4 * DAY,
  },
  {
    title: "Explain SHAP values for the churn model",
    first: "Which features push the score up for enterprise accounts?",
    agent: "antigravity",
    surface: "desktop",
    account: "Personal",
    project: "~/research/churn",
    tokens: 27_000,
    minutes: 5 * DAY,
  },
  {
    title: "Set up pre-commit hooks",
    first: "ruff, mypy and a secret scanner on every commit.",
    agent: "cursor",
    surface: "desktop",
    account: "Personal",
    project: "~/code/etl",
    tokens: 6_000,
    minutes: 7 * DAY,
  },
  {
    title: "Summarize Q3 incident reports",
    first: "Group the 14 reports by cause and list the fixes still open.",
    agent: "claude",
    surface: "desktop",
    account: "Old Pro account",
    project: "~/docs",
    tokens: 19_000,
    minutes: 14 * DAY,
  },
];

type Summary = S["SessionSummary"];
const summary = (row: Row, index: number): Summary => ({
  key: `${row.agent}:demo:${String(index + 1)}`,
  agent: row.agent,
  agent_name: AGENTS.find((a) => a.id === row.agent)?.name ?? row.agent,
  profile_id: `${row.agent}-demo`,
  account_name: row.account,
  account_email: null,
  title: row.title,
  preview: row.first,
  cwd: row.project,
  started_in: row.surface,
  surfaces: [row.surface],
  listed_in: [row.surface],
  history_profiles: [],
  models: [],
  archived: false,
  live: row.live === true,
  message_count: 142,
  est_tokens: row.tokens,
  size_bytes: 1_200_000,
  created_at: ago(row.minutes + 90),
  updated_at: ago(row.minutes),
});

export const SESSIONS = ROWS.map(summary);
const session = (index: number): S["SessionSummary"] => {
  const found = SESSIONS[index];
  if (found === undefined) throw new Error(`no demo session ${String(index)}`);
  return found;
};

export const SESSION_PAGE = { items: SESSIONS, total: 1284, next_cursor: null } satisfies S["SessionPage"];

/** The session the viewer board shows. */
export const VIEWED_KEY = "claude:demo:1";
export const SESSION_DETAIL = {
  ...summary(
    {
      title: "Fix flaky OAuth refresh test",
      first: "",
      agent: "claude",
      surface: "cli",
      account: "Work (Max)",
      project: "~/code/billing-api",
      tokens: 88_000,
      minutes: 12,
      live: true,
    },
    0,
  ),
  key: VIEWED_KEY,
  account_email: "work@example.com",
  models: ["claude-opus-4-6"],
  created_at: "2026-12-08T09:12:00Z",
  resume_command: "claude --resume 7f3c2a91",
  sources: [{ path: "~/.claude/projects/-home-me-code-billing-api/7f3c2a91.jsonl", role: "transcript" }],
  changes: ["delete", "rename", "edit", "fork"],
} satisfies S["SessionDetail"];

const text = (value: string) => ({ type: "text" as const, text: value });
const message = (
  id: string,
  role: "user" | "assistant" | "tool",
  hhmm: string,
  blocks: S["MessageOut"]["blocks"],
): S["MessageOut"] => ({
  id,
  role,
  blocks,
  parent_id: null,
  model: role === "assistant" ? "claude-opus-4-6" : null,
  other_branches: 0,
  surface: "cli",
  timestamp: `2026-12-08T${hhmm}:00Z`,
  usage: null,
});

export const MESSAGES = {
  items: [
    message("m1", "user", "09:12", [
      text(
        "The refresh-token test fails about one run in five on CI. Find out why and fix it without slowing the suite down.",
      ),
    ]),
    message("m2", "assistant", "09:12", [
      text("I'll run the test 20 times to reproduce the failure, then read the refresh logic."),
      {
        type: "tool_call",
        call_id: "c1",
        name: "Bash",
        input: { command: "for i in $(seq 20); do npx vitest run auth/refresh.spec.ts; done" },
      },
    ]),
    message("m3", "tool", "09:13", [
      { type: "tool_result", call_id: "c1", is_error: true, output: "FAIL  test/auth/refresh.spec.ts\n4 of 20 failed" },
    ]),
    message("m4", "assistant", "09:15", [
      { type: "thinking", text: "The expiry is read before the fake timers start.", signed: true },
      text(
        "The test freezes the clock with `vi.useFakeTimers()`, but the token's expiry is read from `Date.now()` before the fake timers start. When a run crosses a second boundary, expiry is off by one and the refresh fires early.",
      ),
    ]),
    message("m5", "assistant", "09:18", [
      { type: "tool_call", call_id: "c2", name: "Edit", input: { file_path: "src/auth/refresh.ts" } },
    ]),
  ],
  total: 142,
  offset: 0,
  next_offset: null,
  prev_offset: null,
  focus: null,
} satisfies S["MessagePage"];

// --- search -----------------------------------------------------------------------------------------------------------

const segments = (...parts: [string, boolean?][]): S["Segment"][] =>
  parts.map(([value, match]) => ({ text: value, match: match === true }));

export const SEARCH_QUERY = "refresh token";
export const SEARCH = {
  problems: [],
  query: {
    terms: [
      { text: "refresh", phrase: false },
      { text: "token", phrase: false },
    ],
    agents: [],
    accounts: [],
    projects: [],
    after: "2026-11-01",
    roles: [],
  },
  total: 18,
  matches: 47,
  facets: {
    agents: [
      { value: "claude", count: 31 },
      { value: "codex", count: 12 },
      { value: "cursor", count: 4 },
    ],
    projects: [
      { value: "billing-api", count: 29 },
      { value: "gateway", count: 14 },
      { value: "mobile-app", count: 4 },
    ],
  },
  results: [
    {
      session: session(0),
      title_match: false,
      match_count: 9,
      hits: [
        {
          message_id: "m1",
          role: "user",
          timestamp: "2026-12-08T09:12:00Z",
          snippet: segments(
            ["The "],
            ["refresh", true],
            ["-"],
            ["token", true],
            [" test fails about one run in five on CI. Find out why and fix it without slowing the suite down."],
          ),
        },
        {
          message_id: "m4",
          role: "assistant",
          timestamp: "2026-12-08T09:15:00Z",
          snippet: segments(
            ["…expiry is read from Date.now() before the fake timers start, so the "],
            ["refresh", true],
            [" fires one second early and the "],
            ["token", true],
            [" check fails…"],
          ),
        },
      ],
    },
    {
      session: { ...session(1), title: "Rotate API keys for the gateway", updated_at: "2026-11-27T16:40:00Z" },
      title_match: false,
      match_count: 6,
      hits: [
        {
          message_id: "m9",
          role: "assistant",
          timestamp: "2026-11-27T16:40:00Z",
          snippet: segments(
            ["Keep the old key valid for 24 hours so clients holding a cached "],
            ["refresh", true],
            [" "],
            ["token", true],
            [" can still exchange it once."],
          ),
        },
      ],
    },
    {
      session: {
        ...session(SESSIONS.length - 1),
        title: "Explain the mobile login flow",
        updated_at: "2026-11-12T10:03:00Z",
      },
      title_match: false,
      match_count: 2,
      hits: [
        {
          message_id: "m2",
          role: "user",
          timestamp: "2026-11-12T10:03:00Z",
          snippet: segments(
            ["Draw the sequence from app start to the first API call, including when the "],
            ["refresh", true],
            [" "],
            ["token", true],
            [" is read from the keychain."],
          ),
        },
      ],
    },
  ],
} satisfies S["SearchResponse"];

// --- skills and MCP servers ------------------------------------------------------------------------------------------

const column = (id: string, label: string, path: string, agent: string, agentName: string): S["ColumnOut"] => ({
  id,
  label,
  path,
  agents: [agent],
  agent_names: [agentName],
  profile_ids: [id],
  scope: "global",
  project: null,
});

type State = "same" | "differs" | "absent";
const row = (
  name: string,
  states: State[],
  columns: S["ColumnOut"][],
  detail: Record<string, unknown> = {},
): S["RowOut"] => ({
  name,
  cells: Object.fromEntries(
    columns.map((c, i) => {
      const state = states[i] ?? "absent";
      return [
        c.id,
        { state, key: state === "absent" ? null : `${name}:${c.id}`, detail: state === "absent" ? {} : detail },
      ];
    }),
  ),
});

const SKILL_COLUMNS = [
  column("claude-work", "Work (Max)", "~/.claude-work/skills", "claude", "Claude Code"),
  column("claude-personal", "Personal", "~/.claude/skills", "claude", "Claude Code"),
  column("codex", "Personal", "~/.codex/skills", "codex", "Codex"),
];
export const SKILLS = {
  columns: SKILL_COLUMNS,
  rows: [
    row("frontend-design", ["same", "same", "differs"], SKILL_COLUMNS, {
      description: "Distinctive visual design for new UI",
    }),
    row("code-review", ["same", "absent", "same"], SKILL_COLUMNS, {
      description: "Review a diff for bugs and risky changes",
    }),
    row("pdf-tools", ["same", "same", "absent"], SKILL_COLUMNS, { description: "Read, split and fill PDF files" }),
    row("sql-style", ["absent", "same", "same"], SKILL_COLUMNS, {
      description: "House style for SQL queries and migrations",
    }),
    row("data-cleaning", ["absent", "same", "differs"], SKILL_COLUMNS, {
      description: "Clean messy CSV and Excel exports",
    }),
    row("release-notes", ["same", "absent", "absent"], SKILL_COLUMNS, {
      description: "Write release notes from merged PRs",
    }),
    row("incident-postmortem", ["same", "same", "same"], SKILL_COLUMNS, {
      description: "Blameless postmortem from an incident thread",
    }),
  ],
} satisfies S["MatrixOut"];

export const SKILL_DESCRIPTIONS: Record<string, string> = {
  "frontend-design": "Guidance for distinctive visual design when building new UI or reshaping an existing one.",
};
export const SKILL_DETAIL = {
  key: "frontend-design:claude-work",
  name: "frontend-design",
  description: "Guidance for distinctive visual design when building new UI or reshaping an existing one.",
  agent: "claude",
  agent_name: "Claude Code",
  profile_id: "claude-work",
  scope: "global",
  project: null,
  path: "~/.claude-work/skills/frontend-design",
  plugin: null,
  content_hash: "a1b2c3",
  exists: true,
  skill_md: "# Frontend design\n\nGuidance for distinctive visual design.",
  tree: [
    { path: "SKILL.md", kind: "file", size: 1200 },
    { path: "references", kind: "dir", size: null },
    { path: "references/typography.md", kind: "file", size: 800 },
    { path: "references/color.md", kind: "file", size: 640 },
    { path: "examples", kind: "dir", size: null },
    { path: "examples/hero.html", kind: "file", size: 2100 },
  ],
  tree_truncated: false,
} satisfies S["SkillDetail"];

const MCP_COLUMNS = [
  column("claude-code", "Claude Code", "~/.claude.json", "claude", "Claude Code"),
  column("claude-desktop", "Claude Desktop", "claude_desktop_config.json", "claude", "Claude Desktop"),
  column("codex", "Codex", "~/.codex/config.toml", "codex", "Codex"),
];
export const MCP = {
  columns: MCP_COLUMNS,
  rows: [
    row("github", ["same", "same", "absent"], MCP_COLUMNS, { transport: "stdio", enabled: true }),
    row("playwright", ["same", "absent", "absent"], MCP_COLUMNS, { transport: "stdio", enabled: true }),
    row("linear", ["same", "same", "absent"], MCP_COLUMNS, { transport: "http", enabled: true }),
    row("postgres", ["same", "same", "same"], MCP_COLUMNS, { transport: "stdio", enabled: true }),
    row("sentry", ["same", "differs", "same"], MCP_COLUMNS, { transport: "stdio", enabled: true }),
    row("filesystem", ["absent", "same", "absent"], MCP_COLUMNS, { transport: "stdio", enabled: true }),
  ],
} satisfies S["MatrixOut"];

export const MCP_DETAIL = {
  key: "github:claude-code",
  name: "github",
  agent: "claude",
  agent_name: "Claude Code",
  profile_id: "claude-code",
  scope: "global",
  project: null,
  source: "~/.claude.json",
  transport: "stdio",
  command: "npx",
  args: ["-y", "@modelcontextprotocol/server-github"],
  url: null,
  env: { GITHUB_TOKEN: "••••••3f9a" },
  headers: {},
  enabled: true,
  extra_keys: [],
  plugin: null,
} satisfies S["McpDetail"];

/** Every route a screen may ask for. `path` has no query string. */
export function respond(method: string, path: string): unknown {
  if (path === "/api/auth/status") return AUTH;
  if (path === "/api/auth/account") return ACCOUNT;
  if (path === "/api/system/status") return STATUS;
  if (path === "/api/accounts") return ACCOUNTS;
  if (path === "/api/sessions/facets") return FACETS;
  if (path === "/api/sessions") return SESSION_PAGE;
  if (path === "/api/sessions/in-use")
    return { keys: SESSION_PAGE.items.filter((item) => item.live).map((item) => item.key) };
  if (path === `/api/sessions/${encodeURIComponent(VIEWED_KEY)}`) return SESSION_DETAIL;
  if (path === `/api/sessions/${encodeURIComponent(VIEWED_KEY)}/messages`)
    return { ...MESSAGES, total: MESSAGES.items.length, next_offset: null };
  if (path === "/api/search") return SEARCH;
  if (path === "/api/skills") return SKILLS;
  if (path.startsWith("/api/skills/")) return SKILL_DETAIL;
  if (path === "/api/mcp") return MCP;
  if (path.startsWith("/api/mcp/")) return MCP_DETAIL;
  if (path === "/api/auth/sessions") return [];
  throw new Error(`parity data has no answer for ${method} ${path}`);
}
