import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { MCP_SERVER, SECRET_VALUE } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { env, signIn } from "./helpers";

/**
 * Sync groups (SDD 10.3): a group made on the MCP servers screen shows the server as missing in Codex, one fix adds it
 * to `config.toml` and changes nothing else, and "Undo" takes it back. The preview does not show the secret.
 */
test("a sync group is added, its drift fixed and the fix undone", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const accounts = (await (await page.request.get("/api/accounts")).json()) as {
    accounts: { id: string; agent: string; kind: string }[];
  };
  const claude = accounts.accounts.find((account) => account.agent === "claude" && account.kind === "config-dir");
  expect(claude, "Claude Code has a profile").toBeDefined();
  const config = join(home, ".codex", "config.toml");
  const before = await hashTree(home);
  const original = readFileSync(config, "utf8");

  await page.goto("/mcp");
  await page.getByRole("button", { name: "Add a group" }).click();
  const form = page.getByRole("dialog", { name: "Add a sync group" });
  await form.getByLabel("Name").fill("acceptance");
  await form.getByLabel("Source: the others are made like it").selectOption(claude?.id ?? "");
  await form.getByRole("checkbox", { name: /^Codex \(/ }).check();
  await form.getByRole("checkbox", { name: MCP_SERVER }).check();
  await form.getByRole("button", { name: "Save the group" }).click();

  const group = page.getByRole("region", { name: "Group acceptance" });
  await expect(group.getByText("1 to fix")).toBeVisible();
  await expect(group.getByRole("row", { name: new RegExp(MCP_SERVER) })).toContainText("Missing");
  await group.getByRole("button", { name: "Fix drift" }).click();
  const preview = page.getByRole("dialog", { name: "Fix drift in acceptance" });
  await expect(preview).toBeVisible();
  expect(await preview.textContent()).not.toContain(SECRET_VALUE);
  await preview.getByRole("button", { name: "Apply" }).click();

  await expect(group.getByText("In sync")).toBeVisible();
  const after = readFileSync(config, "utf8");
  expect(after).toContain(original.trimEnd());
  expect(after).toContain(`[mcp_servers.${MCP_SERVER}`);
  const changed = [...(await hashTree(home))].filter(([path, hash]) => before.get(path) !== hash).map(([path]) => path);
  expect(changed).toEqual([".codex/config.toml"]);

  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("Put back as it was")).toBeVisible();
  expect(await hashTree(home)).toEqual(before);

  await group.getByRole("button", { name: "Remove" }).click();
  await page.getByRole("button", { name: "Remove the group" }).click();
  await expect(group).toHaveCount(0);
});
