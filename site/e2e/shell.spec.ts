import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("the skip link is first and moves focus to the content", async ({ page }) => {
  await page.goto("");
  await page.keyboard.press("Tab");
  await expect(page.locator(":focus")).toHaveText("Skip to content");
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
});

test("the shell passes axe, contrast included", async ({ page }) => {
  for (const path of ["", "docs/", "no-such-page/"]) {
    await page.goto(path);
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`)).toEqual([]);
  }
});

test("nothing is loaded from another origin, and the fonts load", async ({ page }) => {
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  await page.goto("");
  await page.waitForLoadState("networkidle");
  expect(requests.filter((url) => !url.startsWith(`http://127.0.0.1:${process.env.E2E_PORT ?? "4399"}/`) && !url.startsWith("data:"))).toEqual([]);
  expect(await page.evaluate(() => document.fonts.ready.then(() => document.fonts.check('600 20px "IBM Plex Sans Condensed"')))).toBe(true);
  expect(requests.some((url) => url.endsWith(".woff2"))).toBe(true);
});
