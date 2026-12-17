import { expect, test, type Page } from "@playwright/test";

const trackX = (page: Page) => page.getByRole("region", { name: "Supported agents" }).locator("ul").first().evaluate((el) => el.getBoundingClientRect().x);

async function moved(page: Page) {
  const before = await trackX(page);
  await page.waitForTimeout(600);
  return Math.abs((await trackX(page)) - before);
}

test("the agent band moves, and stops while the pointer is on it", async ({ page }) => {
  await page.goto("");
  expect(await moved(page)).toBeGreaterThan(3);
  await page.getByRole("region", { name: "Supported agents" }).hover();
  expect(await moved(page)).toBeLessThan(0.5);
});

test("the agent band stands still, showing each agent once, with reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("");
  const band = page.getByRole("region", { name: "Supported agents" });
  await band.scrollIntoViewIfNeeded();
  expect(await moved(page)).toBeLessThan(0.5);
  await expect(band.locator('ul[aria-hidden="true"]')).toBeHidden();
  for (const item of await band.getByRole("listitem").all()) await expect(item).toBeInViewport();
});
