import { existsSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

import { expect, type Locator, type Page } from "@playwright/test";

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
 * The Claude Code sessions in a home folder, counted without the server: one transcript per session, at
 * `.claude/projects/<project>/<session>.jsonl` (subagent transcripts sit deeper and are not sessions).
 */
export function diskSessionCount(home: string): number {
  const projects = join(home, ".claude", "projects");
  return readdirSync(projects)
    .map((name) => join(projects, name))
    .filter((path) => statSync(path).isDirectory())
    .flatMap((path) => readdirSync(path).filter((name) => name.endsWith(".jsonl"))).length;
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

/** The key Tether.ai gives a session, found by its transcript file name among the sources the API lists. */
export async function sessionKeyOf(page: Page, sessionId: string): Promise<string> {
  const list = (await (await page.request.get("/api/sessions")).json()) as { items: { key: string }[] };
  for (const { key } of list.items) {
    const detail = (await (await page.request.get(`/api/sessions/${key}`)).json()) as { sources: { path: string }[] };
    if (detail.sources.some((source) => source.path.endsWith(`/${sessionId}.jsonl`))) return key;
  }
  throw new Error(`no session lists the transcript ${sessionId}.jsonl`);
}

export interface Row {
  title: string;
  agent: string;
  account: string;
}

/** Every row of the sessions table on the home page (`/`), read from the screen (columns: conversation, agent, account). */
export async function listedSessions(page: Page): Promise<Row[]> {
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
 * What `/accounts` calls each profile: its name (the accessible name of its row, "<agent>: <name>") and the account
 * line under its label (e-mail, else display name, else "No account name on file").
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
    if (lines[1]) labels.add(lines[1]);
  }
  return labels;
}

/** AC-1: every Claude transcript on disk is listed, with agent Claude and an account that `/accounts` names. */
export async function expectFixtureSessionsListed(page: Page): Promise<void> {
  await signIn(page);
  const onDisk = diskSessionCount(env("TETHER_E2E_HOME"));
  expect(onDisk).toBeGreaterThan(0);

  const labels = await accountLabels(page);
  expect(labels.size).toBeGreaterThan(0);

  const rows = await listedSessions(page);
  expect(rows).toHaveLength(onDisk);
  for (const row of rows) {
    expect(row.agent, `agent of "${row.title}"`).toBe("Claude");
    expect(labels, `account "${row.account}" of "${row.title}" is on /accounts`).toContain(row.account);
  }
}
