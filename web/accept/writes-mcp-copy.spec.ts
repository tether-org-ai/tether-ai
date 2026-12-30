import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { MCP_SERVER, SECRET_VALUE } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { change, env, post, profileOf, signIn, undo } from "./helpers";

interface Matrix {
  columns: { id: string; agents: string[] }[];
  rows: { name: string; cells: Record<string, { key?: string | null }> }[];
}

/**
 * AC-9 and AC-17 (SRS section 13), without the remote server: copy an MCP server from Claude Code to another agent.
 * The target's file gains the server and keeps what it had, nothing else in the home changes, and the preview does not
 * show the secret. The blocked remote server is tested in `tests/api/test_mcp_writes.py`.
 */
const TARGETS = [
  { criterion: "AC-9", agent: "codex", file: ".codex/config.toml", entry: `[mcp_servers.${MCP_SERVER}` },
  { criterion: "AC-17", agent: "opencode", file: ".config/opencode/opencode.jsonc", entry: `"${MCP_SERVER}"` },
  { criterion: "AC-17", agent: "cursor-cli", file: ".cursor/mcp.json", entry: `"${MCP_SERVER}"` },
  { criterion: "AC-17", agent: "antigravity", file: ".gemini/config/mcp_config.json", entry: `"${MCP_SERVER}"` },
];

for (const { criterion, agent, file, entry } of TARGETS) {
  test(`${criterion}: copying an MCP server to ${agent} adds it to ${file}, and undo takes it out`, async ({
    page,
  }) => {
    await signIn(page);
    const home = env("TETHER_E2E_HOME");
    const matrix = (await (await page.request.get("/api/mcp")).json()) as Matrix;
    const row = matrix.rows.find((candidate) => candidate.name === MCP_SERVER);
    const claude = matrix.columns.find(
      (column) => column.agents.includes("claude") && !column.agents.includes("codex"),
    );
    const key = claude === undefined ? undefined : row?.cells[claude.id]?.key;
    expect(key, "the server is in a Claude column").toBeTruthy();
    const target = await profileOf(page, agent);
    const config = join(home, file);
    const before = await hashTree(home);
    const original = readFileSync(config, "utf8");

    const plan = await post(page, "/api/plans/mcp_copy", { keys: [key], targets: [{ profile_id: target }] });
    expect(plan.status, JSON.stringify(plan.json)).toBe(200);
    expect(JSON.stringify(plan.json)).not.toContain(SECRET_VALUE);

    const operation = await change(page, "mcp_copy", { keys: [key], targets: [{ profile_id: target }] });

    expect(readFileSync(config, "utf8")).not.toBe(original);
    expect(readFileSync(config, "utf8")).toContain(entry);
    const after = await hashTree(home);
    expect([...after].filter(([path, hash]) => before.get(path) !== hash).map(([path]) => path)).toEqual([file]);
    await undo(page, operation);
    expect(await hashTree(home)).toEqual(before);
  });
}
