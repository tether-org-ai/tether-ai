import { execSync } from "node:child_process";

import { expect, test, type Page } from "@playwright/test";

import { MCP_SERVER, SECRET_NAME, SKILL_NAME, UNIQUE_PHRASE, UNIQUE_SESSION } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { env, sessionKeyOf, signIn } from "./helpers";

/**
 * AC-5 (SRS section 13): hash all agent folders, use every screen in the UI, hash again: no hash changed. The whole
 * fixture home is hashed, which is stricter than the agent folders alone. In image and compose mode the home is mounted
 * read-only, so it is wheel mode (CI's) that proves Tether.ai itself writes nothing there.
 */

/** A screen is open once its main heading shows and nothing on it says it failed. */
async function visit(page: Page, path: string, heading: string | RegExp): Promise<void> {
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveCount(0);
}

test("AC-5: using every screen, exporting and rescanning writes nothing in the agent folders", async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const data = env("TETHER_E2E_DATA");
  const before = await hashTree(home);
  const dataBefore = await hashTree(data);
  expect(before.size).toBeGreaterThan(10);

  const key = await sessionKeyOf(page, UNIQUE_SESSION);
  await page.goto("/");
  await expect(page.getByRole("table", { name: "Sessions" })).toBeVisible();
  await page.goto(`/sessions/${key}`);
  await expect(page.getByRole("feed", { name: "Messages" })).toBeVisible();
  await page.getByRole("button", { name: "Export" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: /Markdown/ }).click();
  await (await download).path();

  await visit(page, "/search", "Search");
  await page.getByRole("searchbox", { name: "Search sessions" }).fill(UNIQUE_PHRASE);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Results" }).getByRole("article")).toHaveCount(1);

  await page.goto("/skills");
  await page.getByRole("table").getByRole("link", { name: SKILL_NAME, exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/skills/${SKILL_NAME}`));
  await expect(page.getByRole("list", { name: "Files" })).toBeVisible();

  await page.goto("/mcp");
  await page.getByRole("table").getByRole("link", { name: MCP_SERVER, exact: true }).click();
  await page.getByRole("button", { name: `Reveal ${SECRET_NAME}` }).click();
  await page.getByRole("button", { name: `Hide ${SECRET_NAME}` }).click();

  await visit(page, "/accounts", /Accounts/);
  await visit(page, "/history", /History/);
  await visit(page, "/settings", /Settings/);
  await visit(page, "/welcome", /./);

  await page.goto("/");
  await expect(page.getByRole("table", { name: "Sessions" })).toBeVisible(); // the shortcut is on
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("combobox", { name: "Go to a screen or a session" })).toBeVisible();
  await page.keyboard.press("Escape");

  // A rescan of every agent: `tether list` brings the index up to date before it prints.
  execSync(`${env("TETHER_E2E_CLI")} list`, { stdio: "ignore" });

  expect(Object.fromEntries(await hashTree(home))).toEqual(Object.fromEntries(before));
  const dataAfter = await hashTree(data);
  const index = (tree: Map<string, string>) => [...tree].filter(([path]) => path.startsWith("index.db")).join();
  expect(index(dataAfter), "the index in the data folder did change: the test watched a live install").not.toBe(
    index(dataBefore),
  );
});
