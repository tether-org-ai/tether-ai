import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("on a wide screen the sidebar, the page and its contents sit side by side", async ({ page }) => {
  await page.goto("docs/");
  const sidebar = (await page.getByRole("navigation", { name: "Docs" }).boundingBox())!;
  const article = (await page.locator("article").boundingBox())!;
  const toc = (await page.getByRole("navigation", { name: "On this page" }).boundingBox())!;
  expect(sidebar.x + sidebar.width).toBeLessThanOrEqual(article.x);
  expect(article.x + article.width).toBeLessThanOrEqual(toc.x);
  expect(article.width).toBeLessThan(720);
  await expect(page.getByRole("button", { name: "Docs menu" })).toBeHidden();
});

test("on a phone the sidebar is a menu that traps focus and closes with Escape", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("docs/");
  await expect(page.getByRole("navigation", { name: "Docs" })).toBeHidden();
  await page.getByRole("button", { name: "Docs menu" }).click();
  const dialog = page.getByRole("dialog", { name: "Docs menu" });
  await expect(dialog.getByRole("link", { name: "Documentation" })).toBeVisible();
  for (let i = 0; i < 60; i++) await page.keyboard.press("Tab");
  expect(await page.evaluate(() => !!document.activeElement?.closest('[role="dialog"]'))).toBe(true);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

test("a docs page passes axe with contrast", async ({ page }) => {
  await page.goto("docs/");
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`)).toEqual([]);
});

test.describe("without JavaScript", () => {
  test.use({ javaScriptEnabled: false });

  for (const [width, floor] of [
    [1440, 560],
    [1000, 500],
    [390, 340],
  ] as const) {
    test(`the sidebar and a readable article are both there at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.goto("docs/");
      await expect(page.getByRole("navigation", { name: "Docs" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Docs menu" })).toBeHidden();
      expect((await page.locator("article").boundingBox())!.width).toBeGreaterThan(floor);
    });
  }
});

test("text keeps its width when the web fonts arrive late", async ({ page }) => {
  const widths = () =>
    page.evaluate(async () => {
      await document.fonts.ready;
      // The width of the text on one line, in the body face and in the heading face.
      return ["article p", "article h1"].map((selector) => {
        const el = document.querySelector<HTMLElement>(selector)!;
        el.style.width = "max-content";
        el.style.maxWidth = "none";
        return el.getBoundingClientRect().width;
      });
    });
  await page.goto("docs/");
  const plex = await widths();
  await page.route(/\.woff2?$/, (route) => route.abort());
  await page.reload();
  const fallback = await widths();
  plex.forEach((width, i) => expect(Math.abs(fallback[i]! / width - 1)).toBeLessThan(0.03));
});
