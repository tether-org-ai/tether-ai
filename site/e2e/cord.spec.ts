import { expect, test, type Page } from "@playwright/test";

const SEQUENCE = ["claude", "codex", "cursor", "opencode", "antigravity", "copilot", "claude"];
const dot = (page: Page) => page.locator("[data-cord-dot]");

async function ready(page: Page, path = "") {
  await page.goto(path);
  await expect(page.locator('svg[data-cord-ready="true"]')).toBeAttached();
  await page.evaluate(() => document.fonts.ready);
}

const frames = (page: Page) => page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));

async function scrollTo(page: Page, top: number) {
  await page.evaluate((y) => window.scrollTo({ top: y, behavior: "instant" }), top);
  await frames(page);
}

/** For each station node, its centre's distance to the cord, in pixels. */
const distances = (page: Page) =>
  page.evaluate(() => {
    const path = document.querySelector<SVGPathElement>("path[data-cord-track]")!;
    const origin = path.ownerSVGElement!.getBoundingClientRect();
    // Reading a point off a path is slow, so look coarsely first and finely only around the closest.
    const length = path.getTotalLength();
    const coarse: { s: number; p: DOMPoint }[] = [];
    for (let s = 0; s <= length; s += 8) coarse.push({ s, p: path.getPointAtLength(s) });
    return [...document.querySelectorAll(".cord-node")].map((node) => {
      const box = node.getBoundingClientRect();
      const x = box.x + box.width / 2 - origin.x;
      const y = box.y + box.height / 2 - origin.y;
      const away = (p: DOMPoint) => Math.hypot(p.x - x, p.y - y);
      const near = coarse.reduce((best, sample) => (away(sample.p) < away(best.p) ? sample : best));
      let closest = away(near.p);
      for (let s = near.s - 8; s <= near.s + 8; s += 0.5) closest = Math.min(closest, away(path.getPointAtLength(s)));
      return closest;
    });
  });

async function expectThroughEveryStation(page: Page) {
  // Measuring is deferred to the next frame after a layout change.
  await expect.poll(async () => Math.max(...(await distances(page)))).toBeLessThan(1.5);
  expect(await distances(page)).toHaveLength(6);
}

const dotY = async (page: Page) => {
  const box = (await dot(page).locator("> div").boundingBox())!;
  return box.y + box.height / 2;
};

const nodeDocumentY = (page: Page, i: number) =>
  page.locator(".cord-node").nth(i).evaluate((el) => el.getBoundingClientRect().y + window.scrollY + el.clientHeight / 2);

test("the cord passes through every station once the page has settled", async ({ page }) => {
  await ready(page);
  await page.waitForLoadState("load");
  await expectThroughEveryStation(page);
});

test("the cord follows a resize halfway down", async ({ page }) => {
  await ready(page);
  await scrollTo(page, 2000);
  await page.setViewportSize({ width: 1100, height: 900 });
  await expectThroughEveryStation(page);
  await expect.poll(async () => Math.abs((await dotY(page)) - 0.55 * 900)).toBeLessThan(2);
});

test("the dot rides at 55% of the screen while scrolling", async ({ page }) => {
  await ready(page);
  for (const top of [900, 1600, 2600, 3500]) {
    await scrollTo(page, top);
    await expect.poll(async () => Math.abs((await dotY(page)) - 0.55 * 900)).toBeLessThan(2);
  }
});

test("each station changes the logo and lights its node", async ({ page }) => {
  await ready(page);
  await expect(dot(page)).toHaveAttribute("data-logo", "claude");
  for (let i = 0; i < 6; i++) {
    await scrollTo(page, (await nodeDocumentY(page, i)) - 0.55 * 900 + 12);
    await expect(dot(page)).toHaveAttribute("data-logo", SEQUENCE[i + 1]!);
    await expect(page.locator(".cord-node").nth(i)).toHaveAttribute("data-passed", "");
  }
});

test("landing partway down puts the dot in the right place without scrolling", async ({ page }) => {
  await ready(page, "#privacy");
  const privacy = page.locator("#privacy");
  await expect(privacy).toBeInViewport();
  await expect
    .poll(async () => {
      const box = (await privacy.boundingBox())!;
      const y = await dotY(page);
      return y > box.y - 40 && y < box.y + box.height + 40;
    })
    .toBe(true);
});

test("with nothing to scroll, the whole cord is drawn and the dot rests on the ring", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 9000 });
  await ready(page);
  const ring = (await page.locator("[data-ring]").boundingBox())!;
  await expect.poll(async () => Math.abs((await dotY(page)) - (ring.y + ring.height / 2))).toBeLessThan(2);
  await expect(page.locator("path[data-cord-travelled]").first()).toHaveAttribute("stroke-dashoffset", "0");
});

test("at the very bottom of a tall screen the dot still reaches the ring", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 2000 });
  await ready(page);
  await scrollTo(page, 100_000);
  const ring = (await page.locator("[data-ring]").boundingBox())!;
  await expect.poll(async () => Math.abs((await dotY(page)) - (ring.y + ring.height / 2))).toBeLessThan(2);
});

test("with reduced motion the logo changes without a pop or a transition", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await ready(page);
  await scrollTo(page, (await nodeDocumentY(page, 0)) - 0.55 * 900 + 12);
  await expect(dot(page)).toHaveAttribute("data-logo", "codex");
  expect(await dot(page).locator("> div").evaluate((el) => getComputedStyle(el).transitionDuration)).toBe("0s");
  expect(await dot(page).locator("> div").evaluate((el) => getComputedStyle(el).scale)).toBe("none");
});

test("on a phone the cord runs down the left edge through every node", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await ready(page);
  await expectThroughEveryStation(page);
  for (let i = 0; i < 6; i++) {
    const box = (await page.locator(".cord-node").nth(i).boundingBox())!;
    expect(box.x + box.width / 2).toBeLessThan(60);
  }
});

for (const width of [1440, 1100, 880, 390]) {
  test(`the cord never runs through text at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await ready(page);
    await expectThroughEveryStation(page);
    const crossed = await page.evaluate(() => {
      const path = document.querySelector<SVGPathElement>("path[data-cord-track]")!;
      const origin = path.ownerSVGElement!.getBoundingClientRect();
      const points: { x: number; y: number }[] = [];
      const length = path.getTotalLength();
      for (let s = 0; s <= length; s += 6) {
        const p = path.getPointAtLength(s);
        points.push({ x: p.x + origin.x, y: p.y + origin.y });
      }
      // Text the cord could show behind: headings, paragraphs and captions outside the (opaque) illustrations. Text hidden for sighted readers (sr-only) is not shown, so it cannot be crossed.
      return [...document.querySelectorAll("main :is(h1, h2, h3, p, figcaption)")]
        .filter((el) => !el.closest("figure[aria-label], [data-on-cord], .sr-only"))
        .filter((el) => {
          const range = document.createRange();
          range.selectNodeContents(el);
          return [...range.getClientRects()].some((r) => points.some((p) => p.x > r.left - 3 && p.x < r.right + 3 && p.y > r.top && p.y < r.bottom));
        })
        .map((el) => el.textContent!.slice(0, 40));
    });
    expect(crossed).toEqual([]);
  });
}

// Left at the corner for even one frame, it hangs over the screen's edge, which in Arabic makes the page wider.
test("the dot is in its place from the moment it is added", async ({ page }) => {
  await page.addInitScript(() => {
    new MutationObserver((_, observer) => {
      const added = document.querySelector<HTMLElement>("[data-cord-dot]");
      if (!added) return;
      observer.disconnect();
      document.documentElement.dataset.dotAtFirst = added.style.transform || "not placed";
    }).observe(document, { childList: true, subtree: true });
  });
  await page.goto("ar/");
  await expect(page.locator("html")).toHaveAttribute("data-dot-at-first", /^translate\(/);
});
