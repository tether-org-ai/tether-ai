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

  test("previous and next are there", async ({ page }) => {
    await page.goto("docs/install/");
    const pager = page.getByRole("navigation", { name: "Previous and next" });
    await expect(pager.getByRole("link")).toHaveText([/Previous: Documentation/, /Next: First run/]);
  });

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

test("every page in the sitemap passes axe with contrast and fits a phone", async ({ page, request }) => {
  test.setTimeout(240_000);
  const sitemap = await (await request.get("sitemap.xml")).text();
  const paths = [...sitemap.matchAll(/<loc>[^<]*\/tether-ai\/([^<]*)<\/loc>/g)].map((m) => m[1]!);
  expect(paths.length).toBeGreaterThan(30);
  await page.setViewportSize({ width: 390, height: 844 });
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(`${page.url()}: ${error.message}`));
  for (const path of paths) {
    await page.goto(path);
    const { violations } = await new AxeBuilder({ page }).analyze();
    for (const v of violations) problems.push(`/${path} ${v.id}: ${v.nodes[0]!.html}`);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (overflow > 1) problems.push(`/${path} scrolls sideways by ${overflow}px`);
  }
  expect(problems).toEqual([]);
});

test("on a phone the command tables fit, and no option breaks after its dashes", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("docs/reference/cli/");
  const widths = await page
    .locator("article [role=region]")
    .evaluateAll((regions) => regions.map((r) => r.scrollWidth - r.clientWidth));
  expect(Math.max(...widths)).toBeLessThanOrEqual(1);
  const broken = await page.locator("article td").evaluateAll((cells) =>
    cells.flatMap((cell) => {
      const out: string[] = [];
      const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        for (const flag of node.textContent!.matchAll(/--[a-z-]+/g)) {
          const range = document.createRange();
          range.setStart(node, flag.index);
          range.setEnd(node, flag.index + flag[0].length);
          if (range.getClientRects().length > 1) out.push(flag[0]);
        }
      }
      return out;
    }),
  );
  expect(broken).toEqual([]);
});
