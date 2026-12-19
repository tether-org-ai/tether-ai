import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const ready = async (page: Page, path: string) => {
  await page.goto(path);
  await expect(page.locator('svg[data-cord-ready="true"]')).toBeAttached();
  await page.evaluate(() => document.fonts.ready);
};

test.describe("the Arabic pages", () => {
  test("are right to left, in Arabic, with the Arabic font", async ({ page }) => {
    await page.goto("ar/");
    const html = page.locator("html");
    await expect(html).toHaveAttribute("lang", "ar");
    await expect(html).toHaveAttribute("dir", "rtl");
    await expect(page.locator("h1")).toContainText("إدارة");
    await page.evaluate(() => document.fonts.ready);
    expect(await page.locator("h2").first().evaluate((el) => getComputedStyle(el).fontFamily)).toContain("IBM Plex Sans Arabic");
    expect(await page.title()).toBe("Tether.ai");
    await page.goto("ar/privacy/");
    expect(await page.title()).toBe("الخصوصية | Tether.ai");
    await expect(page.locator('link[rel="alternate"][hreflang="en"]')).toHaveAttribute("href", /\/tether-ai\/privacy\/$/);
  });

  for (const scheme of ["light", "dark"] as const) {
    for (const path of ["ar/", "ar/privacy/"]) {
      test(`pass axe, contrast included, in ${scheme}: /${path}`, async ({ browser }) => {
        const context = await browser.newContext({ colorScheme: scheme });
        const page = await context.newPage();
        await page.goto(path);
        await page.evaluate(() => document.fonts.ready);
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html.slice(0, 120)).join(" | ")}`)).toEqual([]);
        await context.close();
      });
    }
  }

  for (const width of [320, 390, 768, 1024, 1440, 1920]) {
    test(`do not scroll sideways at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      for (const path of ["ar/", "ar/privacy/"]) {
        await page.goto(path);
        await page.evaluate(() => document.fonts.ready);
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `/${path}`).toBe(true);
      }
    });
  }

  for (const width of [1440, 1100, 880, 390]) {
    test(`have the cord through every station and never through text at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await ready(page, "ar/");
      const result = await page.evaluate(() => {
        const path = document.querySelector<SVGPathElement>("path[data-cord-track]")!;
        const origin = path.ownerSVGElement!.getBoundingClientRect();
        const points: { x: number; y: number }[] = [];
        const length = path.getTotalLength();
        for (let s = 0; s <= length; s += 6) {
          const p = path.getPointAtLength(s);
          points.push({ x: p.x + origin.x, y: p.y + origin.y });
        }
        const offCord = [...document.querySelectorAll(".cord-node")].map((node) => {
          const box = node.getBoundingClientRect();
          const cx = box.x + box.width / 2;
          const cy = box.y + box.height / 2;
          return Math.min(...points.map((p) => Math.hypot(p.x - cx, p.y - cy)));
        });
        const crossed = [...document.querySelectorAll("main :is(h1, h2, h3, p, figcaption)")]
          .filter((el) => !el.closest("figure[aria-label], [data-on-cord], .sr-only"))
          .filter((el) => {
            const range = document.createRange();
            range.selectNodeContents(el);
            return [...range.getClientRects()].some((r) => points.some((p) => p.x > r.left - 3 && p.x < r.right + 3 && p.y > r.top && p.y < r.bottom));
          })
          .map((el) => el.textContent!.slice(0, 40));
        return { offCord, crossed };
      });
      expect(result.offCord).toHaveLength(6);
      for (const distance of result.offCord) expect(distance).toBeLessThan(6);
      expect(result.crossed).toEqual([]);
    });
  }

  test("put the cord on the right on a phone, the other side from the English page", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await ready(page, "ar/");
    for (let i = 0; i < 6; i++) {
      const box = (await page.locator(".cord-node").nth(i).boundingBox())!;
      expect(box.x + box.width / 2).toBeGreaterThan(390 - 60);
    }
  });

  test("keep the commands and the pictures of the app left to right", async ({ page }) => {
    await page.goto("ar/");
    expect(await page.locator("#install .code-block").first().evaluate((el) => getComputedStyle(el).direction)).toBe("ltr");
    expect(await page.locator("figure img").first().evaluate((el) => getComputedStyle(el).direction)).toBe("ltr");
  });
});

test.describe("the language button", () => {
  test("goes to the twin and back, remembering the choice", async ({ page }) => {
    await page.goto("privacy/");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
    await page.getByRole("link", { name: "العربية" }).click();
    await expect(page).toHaveURL(/\/tether-ai\/ar\/privacy\/$/);
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.locator("h1")).toHaveText("الخصوصية");
    await page.getByRole("link", { name: "English" }).click();
    await expect(page).toHaveURL(/\/tether-ai\/privacy\/$/);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.locator("h1")).toHaveText("Privacy");
  });

  test("sends a page with no Arabic twin to the Arabic home page", async ({ page }) => {
    await page.goto("docs/contributing/");
    await page.getByRole("link", { name: "العربية" }).click();
    await expect(page).toHaveURL(/\/tether-ai\/ar\/$/);
  });

  test("opens the Arabic page for a visitor who chose Arabic, until they choose English", async ({ page }) => {
    await page.goto("");
    await page.getByRole("link", { name: "العربية" }).click();
    await expect(page).toHaveURL(/\/ar\/$/);
    await page.goto("");
    await expect(page).toHaveURL(/\/tether-ai\/ar\/$/);
    await page.getByRole("link", { name: "English" }).click();
    await expect(page).toHaveURL(/\/tether-ai\/$/);
    await page.goto("privacy/");
    await expect(page).toHaveURL(/\/tether-ai\/privacy\/$/);
  });

  test("shows a short label on a phone and fits the header", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 700 });
    await page.goto("");
    const link = page.getByRole("link", { name: "العربية" });
    await expect(link).toBeVisible();
    expect((await link.boundingBox())!.width).toBeLessThan(56);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
});
