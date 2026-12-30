import { copyFileSync, existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";

import { expect, type Locator, type Page } from "@playwright/test";

import { hashTree } from "./hash-tree";

/** A variable `scripts/accept.sh` exports. Missing means the suite was started without the harness. */
export function env(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set: run the acceptance suite with scripts/accept.sh`);
  return value;
}

/** Signs in on the main server as the admin the harness created, then waits until the first scan has finished. */
export async function signIn(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Username").fill(env("TETHER_E2E_USERNAME"));
  await page.getByLabel("Password", { exact: true }).fill(env("TETHER_E2E_PASSWORD"));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await waitForScan(page);
}

/** Until the server's first full scan is over, so what it lists is everything on disk. */
export async function waitForScan(page: Page): Promise<void> {
  await expect
    .poll(
      async () => {
        const response = await page.request.get("/api/system/status");
        if (!response.ok()) return false;
        const status = (await response.json()) as {
          index: { scan: { running: boolean } | null; last_full_scan: string | null };
        };
        return status.index.last_full_scan !== null && status.index.scan?.running === false;
      },
      { timeout: 60_000, message: "the first scan did not finish" },
    )
    .toBe(true);
}

/**
 * The sessions in a home folder, counted without the server: one Claude Code transcript per session, at
 * `.claude/projects/<project>/<session>.jsonl` (subagent transcripts sit deeper and are not sessions), and one Codex
 * rollout per session under `.codex/sessions`. OpenCode's are rows of its database: those with a message that no other
 * session started. Cursor's chats are rows of its database that have a name and are no helper's, and the CLI's are its
 * session folders whose `meta.json` has a title, which a helper's has not. Antigravity's are the conversations of its
 * summaries databases that no other one started.
 */
export function diskSessionCount(home: string): number {
  const projects = join(home, ".claude", "projects");
  const claude = readdirSync(projects)
    .map((name) => join(projects, name))
    .filter((path) => statSync(path).isDirectory())
    .flatMap((path) => readdirSync(path).filter((name) => name.endsWith(".jsonl")));
  const others = openCodeSessionCount(home) + cursorChats(home) + cursorCliSessions(home) + antigravitySessions(home);
  return claude.length + rollouts(home).length + others;
}

/** The rows a query finds in a database, read from a copy so that nothing is left beside it. */
function rowsOf(database: string, query: string, values: string[]): Record<string, unknown>[] {
  const folder = mkdtempSync(join(tmpdir(), "tether-accept-db-"));
  try {
    for (const suffix of ["", "-wal"]) {
      if (existsSync(database + suffix)) copyFileSync(database + suffix, join(folder, `copy.db${suffix}`));
    }
    const db = new DatabaseSync(join(folder, "copy.db"));
    try {
      return db.prepare(query).all(...values);
    } finally {
      db.close();
    }
  } finally {
    rmSync(folder, { recursive: true });
  }
}

/** The databases many sessions share, which also hold credentials: undo puts their rows back, and never a copy of the
 * file (ADR-19), so it is their rows that are the same afterwards. */
const SHARED_DATABASES = [".local/share/opencode/opencode.db", ".grok/agent-host/data.sqlite"];

/** Every row of every table of a database, in an order that does not depend on where a row is stored. */
function everyRow(database: string): string {
  const tables = rowsOf(database, "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name", []);
  return JSON.stringify(
    tables.map(({ name }) => [
      name,
      rowsOf(database, `SELECT * FROM "${String(name)}"`, [])
        .map((row) => JSON.stringify(row))
        .sort(),
    ]),
  );
}

/** A home folder as `hashTree` sees it, with the shared databases taken by their rows. */
export async function homeState(home: string): Promise<Map<string, string>> {
  const state = await hashTree(home);
  for (const path of SHARED_DATABASES) if (state.has(path)) state.set(path, everyRow(join(home, path)));
  return state;
}

/** The rows a query finds in a home folder's OpenCode database. */
export function openCodeRows(home: string, query: string, ...values: string[]): Record<string, unknown>[] {
  return rowsOf(join(home, ".local", "share", "opencode", "opencode.db"), query, values);
}

export function cursorChats(home: string): number {
  return rowsOf(
    join(home, ".config", "Cursor", "User", "globalStorage", "state.vscdb"),
    "SELECT composerId FROM composerHeaders WHERE isSubagent = 0 AND json_extract(value, '$.name') IS NOT NULL",
    [],
  ).length;
}

export function cursorCliSessions(home: string): number {
  const folder = join(home, ".grok", "agent-host", "sessions");
  return readdirSync(folder).filter((name) => {
    const meta = JSON.parse(readFileSync(join(folder, name, "meta.json"), "utf8")) as { title?: string };
    return Boolean(meta.title);
  }).length;
}

/** The CLI's database lists conversations of the desktop app too, so each id counts once. */
export function antigravitySessions(home: string): number {
  const own =
    "SELECT conversation_id AS id FROM conversation_summaries WHERE coalesce(parent_conversation_id, '') = ''";
  const found = ["antigravity", "antigravity-cli"].flatMap((app) =>
    rowsOf(join(home, ".gemini", app, "conversation_summaries.db"), own, []).map((row) => String(row.id)),
  );
  return new Set(found).size;
}

export function openCodeSessionCount(home: string): number {
  return openCodeRows(
    home,
    "SELECT id FROM session_v2 s WHERE parent_id IS NULL AND EXISTS (SELECT 1 FROM session_message WHERE session_id = s.id)",
  ).length;
}

/** The Codex rollouts of a home folder, at `.codex/sessions/<year>/<month>/<day>/rollout-<time>-<session id>.jsonl`. */
function rollouts(home: string): string[] {
  const sessions = join(home, ".codex", "sessions");
  return readdirSync(sessions, { recursive: true, encoding: "utf8" })
    .filter((name) => name.endsWith(".jsonl"))
    .map((name) => join(sessions, name));
}

/** The rollout of a Codex session in a home folder. */
export function rolloutPath(home: string, sessionId: string): string {
  const found = rollouts(home).find((path) => path.endsWith(`-${sessionId}.jsonl`));
  if (found === undefined) throw new Error(`no rollout for session ${sessionId} under ${home}`);
  return found;
}

/** The transcript of a Claude Code session in a home folder: `.claude/projects/<project>/<session id>.jsonl`. */
export function transcriptPath(home: string, sessionId: string): string {
  const projects = join(home, ".claude", "projects");
  const found = readdirSync(projects)
    .map((name) => join(projects, name, `${sessionId}.jsonl`))
    .find((path) => existsSync(path));
  if (found === undefined) throw new Error(`no transcript for session ${sessionId} under ${projects}`);
  return found;
}

/** The key Tether.ai gives a session, found among what the API says of each: the name of its transcript file or
 * folder, or for an OpenCode session its id in the command that opens it. */
export async function sessionKeyOf(page: Page, sessionId: string): Promise<string> {
  const list = (await (await page.request.get("/api/sessions?archived=true")).json()) as {
    items: { key: string }[];
  };
  for (const { key } of list.items) {
    const detail = (await (await page.request.get(`/api/sessions/${key}`)).json()) as {
      sources: { path: string }[];
      resume_command: string | null;
    };
    if (detail.resume_command?.endsWith(`opencode --session ${sessionId}`)) return key;
    const named = (path: string) =>
      path.endsWith(`/${sessionId}.jsonl`) ||
      path.endsWith(`-${sessionId}.jsonl`) ||
      path.endsWith(`/${sessionId}/session.sqlite`) ||
      path.includes(`/brain/${sessionId}/`);
    if (detail.sources.some((source) => named(source.path))) return key;
  }
  throw new Error(`no session is ${sessionId}`);
}

export interface Row {
  title: string;
  agent: string;
  account: string;
}

/** Makes the window tall enough for the list to draw every session: it only draws the rows that are in view. */
export async function showAllRows(page: Page): Promise<void> {
  await page.setViewportSize({ width: 1280, height: 3000 });
}

/** Every row of the sessions table on the home page (`/`), read from the screen (columns: conversation, agent, account). */
export async function listedSessions(page: Page): Promise<Row[]> {
  await showAllRows(page);
  await page.goto("/");
  const table = page.getByRole("table", { name: "Sessions" });
  const total = Number(await table.getAttribute("aria-rowcount")) - 1;
  const rows = table.getByRole("row").filter({ has: page.getByRole("cell") });
  await expect(rows).toHaveCount(total);
  // A cell may hold more than its value under it (the conversation's first words, the agent's surface badge):
  // the value is the cell's first line.
  const firstLine = async (cell: Locator) => ((await cell.innerText()).split("\n")[0] ?? "").trim();
  const found: Row[] = [];
  for (const row of await rows.all()) {
    const cells = row.getByRole("cell");
    found.push({
      title: await firstLine(cells.nth(0)),
      agent: await firstLine(cells.nth(1)),
      account: await firstLine(cells.nth(2)),
    });
  }
  return found;
}

/**
 * What `/accounts` calls each profile: its title (the accessible name of its row, "<agent>: <title>") and the parts of
 * the line under it ("e-mail · organization").
 */
export async function accountLabels(page: Page): Promise<Set<string>> {
  await page.goto("/accounts");
  const profiles = page.locator("li[aria-label*=': ']");
  await expect(profiles.first()).toBeVisible();
  const labels = new Set<string>();
  for (const profile of await profiles.all()) {
    const name = (await profile.getAttribute("aria-label")) ?? "";
    labels.add(name.slice(name.indexOf(": ") + 2));
    const lines = (await profile.innerText())
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    // The second line reads "name · e-mail · organization"; a session names its account by one of those parts.
    if (lines[1]) for (const part of lines[1].split(" · ")) labels.add(part);
  }
  return labels;
}

/**
 * AC-1: every session on disk is indexed, and every one that is not archived in its agent is listed, with its agent
 * and an account that `/accounts` names.
 */
export async function expectFixtureSessionsListed(page: Page): Promise<void> {
  await signIn(page);
  const onDisk = diskSessionCount(env("TETHER_E2E_HOME"));
  expect(onDisk).toBeGreaterThan(0);

  const labels = await accountLabels(page);
  expect(labels.size).toBeGreaterThan(0);

  const rows = await listedSessions(page);
  const all = (await (await page.request.get("/api/sessions?archived=true")).json()) as {
    total: number;
    items: { archived: boolean }[];
  };
  expect(all.total).toBe(onDisk);
  expect(rows).toHaveLength(all.items.filter((session) => !session.archived).length);
  expect(rows.filter((row) => row.agent === "Codex")).toHaveLength(2);
  expect(rows.filter((row) => row.agent === "OpenCode")).toHaveLength(openCodeSessionCount(env("TETHER_E2E_HOME")) - 1);
  // one chat and one CLI session of the Cursor fixtures are archived
  expect(rows.filter((row) => row.agent === "Cursor")).toHaveLength(cursorChats(env("TETHER_E2E_HOME")) - 1);
  expect(rows.filter((row) => row.agent === "Cursor CLI")).toHaveLength(cursorCliSessions(env("TETHER_E2E_HOME")) - 1);
  // one desktop conversation of Antigravity's is archived; a sub-agent is not a session
  expect(rows.filter((row) => row.agent === "Antigravity")).toHaveLength(2);
  expect(rows.filter((row) => row.agent === "Antigravity CLI")).toHaveLength(1);
  for (const row of rows) {
    expect(
      ["Claude", "Codex", "OpenCode", "Cursor", "Cursor CLI", "Antigravity", "Antigravity CLI"],
      `agent of "${row.title}"`,
    ).toContain(row.agent);
    expect(labels, `account "${row.account}" of "${row.title}" is on /accounts`).toContain(row.account);
  }
}

/** An unsafe request to the API of the server the page is on, with its origin, as the browser's own would have. */
export async function post(page: Page, path: string, body: unknown): Promise<{ status: number; json: unknown }> {
  const origin = new URL(page.url()).origin;
  const response = await page.request.post(path, { data: body, headers: { origin } });
  const text = await response.text();
  return { status: response.status(), json: text === "" ? null : (JSON.parse(text) as unknown) };
}

/** Wait for a job of the API (apply or undo) and give the operation it made. */
export async function finish(page: Page, jobId: string): Promise<string> {
  let operation = "";
  await expect
    .poll(
      async () => {
        const job = (await (await page.request.get(`/api/jobs/${jobId}`)).json()) as {
          status: string;
          error?: string | null;
          result?: { operation_id?: string } | null;
        };
        if (job.status === "failed") throw new Error(`the job failed: ${job.error ?? "no reason given"}`);
        operation = job.result?.operation_id ?? "";
        return job.status;
      },
      { timeout: 60_000, message: "the job did not finish" },
    )
    .toBe("done");
  return operation;
}

/** Plan a change, apply it, and give the id of the operation that did it (for `undo`). */
export async function change(page: Page, kind: string, params: unknown): Promise<string> {
  const plan = await post(page, `/api/plans/${kind}`, params);
  expect(plan.status, JSON.stringify(plan.json)).toBe(200);
  const applied = await post(page, `/api/plans/${(plan.json as { id: string }).id}/apply`, {});
  expect(applied.status, JSON.stringify(applied.json)).toBe(202);
  return finish(page, (applied.json as { job_id: string }).job_id);
}

/** Undo an operation, and wait until it is undone. */
export async function undo(page: Page, operationId: string): Promise<void> {
  const answered = await post(page, `/api/operations/${operationId}/undo`, {});
  expect(answered.status, JSON.stringify(answered.json)).toBe(202);
  await finish(page, (answered.json as { job_id: string }).job_id);
}

export interface Listed {
  key: string;
  agent: string;
  title: string;
}

/** Every session the server lists, for one agent or for all. */
export async function sessions(page: Page, params: Record<string, string> = {}): Promise<Listed[]> {
  return ((await (await page.request.get("/api/sessions", { params })).json()) as { items: Listed[] }).items;
}

/** The profile that stands for an agent's own command-line sessions. */
export async function profileOf(page: Page, agent: string): Promise<string> {
  const { accounts } = (await (await page.request.get("/api/accounts")).json()) as {
    accounts: { id: string; agent: string; kind: string }[];
  };
  const found = accounts.find((account) => account.agent === agent && account.kind === "config-dir");
  if (found === undefined) throw new Error(`no ${agent} profile`);
  return found.id;
}

export interface Message {
  id: string;
  role: string;
  blocks: { type: string; text?: string; call_id?: string; output?: unknown }[];
}

export async function messages(page: Page, key: string): Promise<Message[]> {
  const answer = await page.request.get(`/api/sessions/${key}/messages`, { params: { limit: "200" } });
  return ((await answer.json()) as { items: Message[] }).items;
}
