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

test.describe("the questions at the end of the page", () => {
  test("start small, grow to show the answer under the pointer or keyboard focus, and leave the page where it is", async ({ page }) => {
    await page.goto("");
    const section = page.getByRole("region", { name: "Questions people ask" });
    await section.scrollIntoViewIfNeeded();
    const box = section.getByRole("group", { name: "Does it do the same thing as T3 Code?" });
    const slot = box.locator("xpath=..");
    const answer = box.locator("[data-faq-answer]");
    const opacity = () => answer.evaluate((el) => getComputedStyle(el).opacity);
    const height = async () => (await box.boundingBox())!.height;
    expect(await opacity()).toBe("0");
    const small = await height();
    expect(small).toBeLessThan(100);
    const slotBefore = await slot.boundingBox();
    const docBefore = await page.evaluate(() => document.documentElement.scrollHeight);
    await box.hover();
    await expect.poll(opacity).toBe("1");
    await expect.poll(height).toBeGreaterThan(small + 40);
    expect(await slot.boundingBox()).toEqual(slotBefore);
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBe(docBefore);
    await page.mouse.move(0, 0);
    await expect.poll(opacity).toBe("0");
    await expect.poll(height).toBe(small);
    await box.focus();
    await expect.poll(opacity).toBe("1");
    await expect.poll(height).toBeGreaterThan(small + 40);
  });

  test("show every answer where there is no hover, as on a phone", async ({ browser }) => {
    const context = await browser.newContext({ hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    await page.goto("");
    const answers = page.locator("[data-faq-answer]");
    await expect(answers).toHaveCount(4);
    for (const answer of await answers.all()) expect(await answer.evaluate((el) => getComputedStyle(el).opacity)).toBe("1");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await context.close();
  });
});
