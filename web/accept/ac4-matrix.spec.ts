import { expect, test, type Locator, type Page } from "@playwright/test";

import {
  ANTIGRAVITY_MCP_SERVER,
  ANTIGRAVITY_SKILL_NAME,
  CODEX_MCP_SERVER,
  CODEX_SKILL_NAME,
  CURSOR_MCP_SERVER,
  CURSOR_SKILL_NAME,
  MCP_DESKTOP_ONLY,
  MCP_SERVER,
  OPENCODE_MCP_SERVER,
  OPENCODE_SKILL_NAME,
  SECRET_NAME,
  SECRET_VALUE,
  SKILL_NAME,
} from "./fixture-facts";
import { signIn } from "./helpers";

/**
 * AC-4 (SRS section 13): open the skills and MCP matrix views. Every fixture skill and server appears in the right
 * cells. Secret values are masked.
 */

/** The cell of a matrix row under the column whose header names a file ending in `file` (the header's hover text). */
async function cell(page: Page, row: string, file: string): Promise<Locator> {
  const table = page.getByRole("table");
  await expect(table).toBeVisible();
  const headers = table.getByRole("row").first().locator("> *");
  const titles = await headers.evaluateAll((cells) => cells.map((c) => c.getAttribute("title") ?? ""));
  const column = titles.findIndex((title) => title.endsWith(file));
  expect(column, `a column for ${file} in ${JSON.stringify(titles)}`).toBeGreaterThan(0);
  const line = table.getByRole("row").filter({ has: page.getByRole("rowheader", { name: new RegExp(`^${row}`) }) });
  return line.locator("> *").nth(column);
}

async function expectNoSecret(page: Page): Promise<void> {
  expect(SECRET_VALUE.length).toBeGreaterThan(8);
  expect(await page.content(), "the secret is not in the page").not.toContain(SECRET_VALUE);
}

test("AC-4: skills and MCP servers sit in the right cells, and secrets stay masked", async ({ page }) => {
  await signIn(page);

  await page.goto("/skills");
  await expect(await cell(page, SKILL_NAME, "/.claude/skills")).toHaveText("Installed");
  await expect(await cell(page, CODEX_SKILL_NAME, "/.codex/skills")).toHaveText("Installed");
  await expect(await cell(page, OPENCODE_SKILL_NAME, "/.config/opencode/skills")).toHaveText("Installed");
  await expect(await cell(page, CURSOR_SKILL_NAME, "/.cursor/skills")).not.toHaveText("Not installed");
  await expect(await cell(page, ANTIGRAVITY_SKILL_NAME, "/.gemini/config/skills")).not.toHaveText("Not installed");
  await expectNoSecret(page);

  await page.goto("/mcp");
  await expect(await cell(page, MCP_SERVER, "/.claude.json")).toHaveText("Set up");
  await expect(await cell(page, MCP_SERVER, "/claude_desktop_config.json")).toHaveText("Set up");
  await expect(await cell(page, MCP_DESKTOP_ONLY, "/.claude.json")).toHaveText("Not set up");
  await expect(await cell(page, MCP_DESKTOP_ONLY, "/claude_desktop_config.json")).toHaveText("Set up");
  // Cursor has a server of this name too, set up another way
  await expect(await cell(page, CODEX_MCP_SERVER, "/.codex/config.toml")).not.toHaveText("Not set up");
  await expect(await cell(page, CODEX_MCP_SERVER, "/.cursor/mcp.json")).not.toHaveText("Not set up");
  await expect(await cell(page, MCP_SERVER, "/.codex/config.toml")).toHaveText("Not set up");
  await expect(await cell(page, MCP_SERVER, "/opencode/opencode.jsonc")).toHaveText("Not set up");
  await expect(await cell(page, OPENCODE_MCP_SERVER, "/opencode/opencode.jsonc")).not.toHaveText("Not set up");
  await expect(await cell(page, CURSOR_MCP_SERVER, "/.cursor/mcp.json")).toHaveText("Set up");
  await expect(await cell(page, MCP_SERVER, "/.cursor/mcp.json")).toHaveText("Not set up");
  await expect(await cell(page, ANTIGRAVITY_MCP_SERVER, "/.gemini/config/mcp_config.json")).toHaveText("Set up");
  await expect(await cell(page, MCP_SERVER, "/.gemini/config/mcp_config.json")).toHaveText("Not set up");
  await expect(page.getByRole("table")).not.toContainText("planted");
  await expectNoSecret(page);

  // The server's details: masked until Reveal, and masked again after Hide.
  await (await cell(page, MCP_SERVER, "/.claude.json")).getByRole("link").click();
  await expect(page.getByRole("button", { name: `Reveal ${SECRET_NAME}` })).toBeVisible();
  await expectNoSecret(page);
  await page.getByRole("button", { name: `Reveal ${SECRET_NAME}` }).click();
  await expect(page.getByText(SECRET_VALUE, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: `Hide ${SECRET_NAME}` }).click();
  await expect(page.getByRole("button", { name: `Reveal ${SECRET_NAME}` })).toBeVisible();
  await expectNoSecret(page);
});
