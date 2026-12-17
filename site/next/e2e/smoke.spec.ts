import { expect, test } from "@playwright/test";

test("home and docs render with one heading", async ({ page }) => {
  for (const path of ["", "docs/"]) {
    await page.goto(path);
    await expect(page.locator("h1")).toHaveCount(1);
    await expect(page.locator("h1")).toBeVisible();
  }
});

test("an address without its slash redirects to it, as GitHub Pages does", async ({ page }) => {
  await page.goto("docs");
  expect(new URL(page.url()).pathname).toBe("/tether-ai/docs/");
});

test("an unknown address shows the not-found page without errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    // Chrome logs the 404 status of the document itself; anything else is ours.
    if (message.type() === "error" && !message.text().includes("status of 404")) errors.push(message.text());
  });
  const response = await page.goto("nope/");
  expect(response?.status()).toBe(404);
  await expect(page.locator("h1")).toHaveText("This page isn't here");
  await page.waitForLoadState("networkidle");
  await expect(page.locator("h1")).toHaveCount(1);
  expect(errors).toEqual([]);
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("pages still read", async ({ page }) => {
    for (const path of ["", "docs/", "nope/"]) {
      await page.goto(path);
      await expect(page.locator("h1")).toBeVisible();
    }
  });
});
