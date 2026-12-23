import { expect, test, type Page } from "@playwright/test";

test.use({ actionTimeout: 5000 });

const header = (page: Page) => page.getByRole("banner");
const background = (page: Page) => header(page).evaluate((el) => getComputedStyle(el).backgroundColor);
const CLEAR = "rgba(0, 0, 0, 0)";
/** Waits until the page is running: before that the header has no scroll listener and links load a new page. */
const ready = async (page: Page, path: string) => {
  await page.goto(path);
  await page.waitForLoadState("networkidle");
};

for (const [name, path, size] of [
  ["the home page", "", { width: 1440, height: 900 }],
  ["the Arabic home page on a phone", "ar/", { width: 390, height: 844 }],
  ["a docs page", "docs/reference/cli/", { width: 1440, height: 900 }],
] as const) {
  test(`the header stays at the top of ${name}, clear at first and solid once the page scrolls under it`, async ({ page }) => {
    await page.setViewportSize(size);
    await ready(page, path);
    expect((await header(page).boundingBox())!.y).toBe(0);
    expect(await background(page)).toBe(CLEAR);

    await page.evaluate(() => window.scrollTo({ top: 900, behavior: "instant" }));
    await expect.poll(() => background(page)).not.toBe(CLEAR);
    const box = (await header(page).boundingBox())!;
    expect(box.y).toBe(0);
    expect(box.width).toBe(await page.evaluate(() => document.documentElement.clientWidth));
    expect(box.height).toBeLessThanOrEqual(80);
    // Nothing of the page is drawn over it.
    const covered = await header(page).evaluate((el) => {
      const { width, height } = el.getBoundingClientRect();
      return [0.02, 0.25, 0.5, 0.75, 0.98].some((x) => !el.contains(document.elementFromPoint(width * x, height / 2)));
    });
    expect(covered).toBe(false);

    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await expect.poll(() => background(page)).toBe(CLEAR);
  });
}

test("a link to a part of a page stops with its heading below the header", async ({ page }) => {
  await ready(page, "");
  await page.evaluate(() => window.scrollTo({ top: 900, behavior: "instant" }));
  await header(page).getByRole("link", { name: "Install" }).click();
  const below = async (selector: string) => {
    const bar = (await header(page).boundingBox())!;
    const box = (await page.locator(selector).boundingBox())!;
    return box.y - (bar.y + bar.height);
  };
  // Near the header, and not under it. It is read until it holds, as the page scrolls there smoothly.
  const near = async (selector: string) => {
    const y = await below(selector);
    return y >= 12 && y <= 80;
  };
  await expect.poll(() => near("#install h2")).toBe(true);
  await page.waitForTimeout(400);
  expect(await near("#install h2")).toBe(true);

  await ready(page, "docs/reference/cli/#sessions");
  await expect.poll(() => near("#sessions")).toBe(true);
});

test("moving to the header with the keyboard leaves the page where it is", async ({ page }) => {
  await ready(page, "");
  await page.evaluate(() => window.scrollTo({ top: 900, behavior: "instant" }));
  await header(page).getByRole("link", { name: "Docs" }).focus();
  await page.keyboard.press("Tab");
  await page.waitForTimeout(400);
  expect(await page.evaluate(() => window.scrollY)).toBe(900);
});

test("the list of a docs page's parts stays below the header", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await ready(page, "docs/reference/cli/");
  await page.evaluate(() => window.scrollTo({ top: 900, behavior: "instant" }));
  const bar = (await header(page).boundingBox())!;
  const toc = (await page.getByRole("navigation", { name: "On this page" }).boundingBox())!;
  expect(toc.y).toBeGreaterThanOrEqual(bar.y + bar.height);
});

test("the phone menu opens over the page, where the reader is, and fits a short screen", async ({ page }) => {
  await page.setViewportSize({ width: 640, height: 320 });
  await ready(page, "");
  await page.evaluate(() => window.scrollTo({ top: 900, behavior: "instant" }));
  await page.getByRole("button", { name: "Menu" }).click();
  const menu = page.locator("#mobile-nav");
  await expect(menu).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => window.scrollY)).toBe(900);
  await menu.getByRole("link", { name: "Changelog" }).scrollIntoViewIfNeeded();
  await expect(menu.getByRole("link", { name: "Changelog" })).toBeInViewport();
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  test("the header is solid from the start, so text never shows through it", async ({ page }) => {
    await page.goto("");
    expect(await background(page)).not.toBe(CLEAR);
  });
});
