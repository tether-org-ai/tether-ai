import { expect, test, type Page } from "@playwright/test";

const trackX = (page: Page) => page.getByRole("region", { name: "Works with the most popular coding agents" }).locator("ul").first().evaluate((el) => el.getBoundingClientRect().x);

async function moved(page: Page) {
  const before = await trackX(page);
  await page.waitForTimeout(600);
  return Math.abs((await trackX(page)) - before);
}

test("the agent band moves, and stops while the pointer is on it", async ({ page }) => {
  await page.goto("");
  expect(await moved(page)).toBeGreaterThan(3);
  await page.getByRole("region", { name: "Works with the most popular coding agents" }).hover();
  expect(await moved(page)).toBeLessThan(0.5);
});

test("the agent band stands still, showing each agent once, with reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("");
  const band = page.getByRole("region", { name: "Works with the most popular coding agents" });
  await band.scrollIntoViewIfNeeded();
  expect(await moved(page)).toBeLessThan(0.5);
  await expect(band.locator('ul[aria-hidden="true"]')).toBeHidden();
  for (const item of await band.getByRole("listitem").all()) await expect(item).toBeInViewport();
});

test("on a phone every station shows its title above its illustration, without overflowing", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("");
  for (const station of await page.locator("[data-station]").all()) {
    const title = (await station.locator("h3").boundingBox())!;
    const figure = (await station.locator("figure").boundingBox())!;
    expect(title.y + title.height).toBeLessThanOrEqual(figure.y);
    expect(figure.x + figure.width).toBeLessThanOrEqual(390);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("every feature and privacy point is readable", async ({ page }) => {
    await page.goto("");
    await expect(page.locator("[data-station] h3")).toHaveCount(6);
    for (const heading of await page.locator("h2, h3").all()) await expect(heading).toBeVisible();
  });
});
