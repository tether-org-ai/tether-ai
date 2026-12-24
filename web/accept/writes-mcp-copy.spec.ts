import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { MCP_SERVER, SECRET_VALUE } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { change, env, post, signIn, undo } from "./helpers";

interface Matrix {
  columns: { id: string; agents: string[] }[];
  rows: { name: string; cells: Record<string, { key?: string | null }> }[];
}

/**
 * AC-9 (SRS section 13), without the remote server: copy an MCP server from Claude Code to Codex. The `config.toml`
 * gains the server and keeps every comment and other setting, nothing else in the home changes, and the preview does
 * not show the secret. The blocked remote server is tested in `tests/api/test_mcp_writes.py`.
 */
test("AC-9: copying an MCP server to Codex adds one table to config.toml and undo restores it", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const matrix = (await (await page.request.get("/api/mcp")).json()) as Matrix;
  const row = matrix.rows.find((candidate) => candidate.name === MCP_SERVER);
  const claude = matrix.columns.find((column) => column.agents.includes("claude") && !column.agents.includes("codex"));
  const key = claude === undefined ? undefined : row?.cells[claude.id]?.key;
  expect(key, "the server is in a Claude column").toBeTruthy();
  const accounts = (await (await page.request.get("/api/accounts")).json()) as {
    accounts: { id: string; agent: string; kind: string }[];
  };
  const codex = accounts.accounts.find((account) => account.agent === "codex" && account.kind === "config-dir");
  expect(codex, "Codex has a profile").toBeDefined();
  const config = join(home, ".codex", "config.toml");
  const before = await hashTree(home);
  const original = readFileSync(config, "utf8");

  const plan = await post(page, "/api/plans/mcp_copy", { keys: [key], targets: [{ profile_id: codex?.id }] });
  expect(plan.status, JSON.stringify(plan.json)).toBe(200);
  expect(JSON.stringify(plan.json)).not.toContain(SECRET_VALUE);

  const operation = await change(page, "mcp_copy", { keys: [key], targets: [{ profile_id: codex?.id }] });

  const after = readFileSync(config, "utf8");
  expect(after).toContain(original.trimEnd());
  expect(after).toContain(`[mcp_servers.${MCP_SERVER}`);
  const changed = [...(await hashTree(home))].filter(([path, hash]) => before.get(path) !== hash).map(([path]) => path);
  expect(changed).toEqual([".codex/config.toml"]);
  await undo(page, operation);
  expect(await hashTree(home)).toEqual(before);
});
