import { expect, test } from "@playwright/test";

import { expectFixtureSessionsListed, signIn, waitForScan } from "./helpers";

/**
 * AC-1 (SRS section 13): run Tether.ai on the fixture machine. Every fixture session is listed with the right agent and
 * account, and the count matches the files on disk. The count on disk is taken independently of the server, by
 * listing the transcript files.
 */
test("AC-1: every session on disk is listed, with its agent and account", async ({ page }) => {
  await expectFixtureSessionsListed(page);
});

/** FR-SES-02: with an agent chosen, the other filters hold only what that agent has, and each finds something. */
test("the filters of the list offer only what fits the other filters", async ({ page }) => {
  await signIn(page);
  await waitForScan(page);
  await page.goto("/");
  const accounts = async () => {
    await page.getByRole("button", { name: "Any account" }).click();
    const names = await page.getByRole("menuitemcheckbox").allTextContents();
    await page.keyboard.press("Escape");
    return names;
  };
  await expect(page.getByRole("table", { name: "Sessions" })).toBeVisible();
  const all = await accounts();

  await page.getByRole("button", { name: "All agents" }).click();
  await page.getByRole("menuitemcheckbox", { name: /^Codex/ }).click();
  await page.keyboard.press("Escape");
  await expect.poll(async () => (await accounts()).length).toBeLessThan(all.length);
  const codex = await accounts();
  expect(codex.length).toBeGreaterThan(0);
  expect(all).toEqual(expect.arrayContaining(codex));

  await page.getByRole("button", { name: "Any account" }).click();
  await page.getByRole("menuitemcheckbox").first().click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("table", { name: "Sessions" }).getByRole("link").first()).toBeVisible();
});
