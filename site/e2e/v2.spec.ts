import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

for (const scheme of ["light", "dark"] as const) {
  test.describe(`${scheme} theme`, () => {
    test.use({ colorScheme: scheme });

    test("follows the system on the first visit", async ({ page }) => {
      await page.goto("");
      await expect(page.locator("html")).toHaveAttribute("data-theme", scheme);
      expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).toBe(
        scheme === "dark" ? "rgb(14, 20, 29)" : "rgb(246, 247, 249)",
      );
    });

    for (const path of ["", "docs/", "docs/agents/claude/", "privacy/", "docs/reference/cli/"]) {
      test(`passes axe, contrast included, on /${path}`, async ({ page }) => {
        await page.goto(path);
        await page.evaluate(() => document.fonts.ready);
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html.slice(0, 120)).join(" | ")}`)).toEqual([]);
      });
    }
  });
}

test("the theme follows the system live until the button is used, and a click on the system's theme goes back to following it", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("");
  const html = page.locator("html");
  const button = page.getByRole("button", { name: /^Switch to (dark|light) theme$/ });
  await expect(page.getByRole("radiogroup")).toHaveCount(0);
  await expect(html).toHaveAttribute("data-theme", "light");
  await expect(button).toHaveAccessibleName("Switch to dark theme");
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(html).toHaveAttribute("data-theme", "dark");
  await expect(button).toHaveAccessibleName("Switch to light theme");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(html).toHaveAttribute("data-theme", "light");

  await button.click(); // dark, which the system (light) does not have: remembered
  await expect(html).toHaveAttribute("data-theme", "dark");
  // The script in the head sets the theme before any paint, so it is there by the time the page has parsed.
  await page.reload();
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe("dark");
  await expect(button).toHaveAccessibleName("Switch to light theme");
  await page.emulateMedia({ colorScheme: "dark" });
  await page.emulateMedia({ colorScheme: "light" });
  await expect(html).toHaveAttribute("data-theme", "dark");

  await button.click(); // light is the system's own theme: back to following the system
  await expect(html).toHaveAttribute("data-theme", "light");
  expect(await page.evaluate(() => localStorage.getItem("tether-theme"))).toBeNull();
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(html).toHaveAttribute("data-theme", "dark");
});

test("the title changes its word every two seconds, and stops under the pointer", async ({ page }) => {
  await page.goto("");
  const active = page.locator("[data-rotating] [data-active]");
  await expect(active).toHaveAttribute("data-word", "sessions");
  await expect(active).toHaveAttribute("data-word", "MCPs", { timeout: 3500 });
  await page.locator("h1").hover();
  const frozen = await active.getAttribute("data-word");
  await page.waitForTimeout(2600);
  expect(await active.getAttribute("data-word")).toBe(frozen);
});

test("the title keeps its width while the word changes", async ({ page }) => {
  await page.goto("");
  const width = () => page.locator("[data-rotating]").evaluate((el) => el.getBoundingClientRect().width);
  const before = await width();
  await expect(page.locator("[data-rotating] [data-active]")).toHaveAttribute("data-word", "MCPs", { timeout: 3500 });
  expect(Math.abs((await width()) - before)).toBeLessThan(1);
});

test("a station's card glows while the pointer is on it, and its dot does not", async ({ page }) => {
  await page.goto("");
  const row = page.locator("[data-station=move]");
  await row.scrollIntoViewIfNeeded();
  const shadow = (selector: string) => row.locator(selector).evaluate((el) => getComputedStyle(el).boxShadow);
  await page.mouse.move(2, 2);
  expect(await shadow(".station-card")).toBe("none");
  await row.locator("h3").hover();
  await expect.poll(() => shadow(".station-card")).not.toBe("none");
  expect(await shadow(".cord-node")).toBe("none");
});

test("the install panel follows the tabs", async ({ page }) => {
  await page.goto("");
  const panel = page.locator("#install [role=tabpanel]:not([hidden])");
  await expect(panel).toContainText("uv tool install tether-hub");
  await page.getByRole("tab", { name: "Windows" }).click();
  await expect(panel).toContainText("install.ps1");
  await page.getByRole("tab", { name: "pip" }).click();
  await expect(panel).toContainText("Scripts\\pip");
  await page.getByRole("tab", { name: "Docker" }).click();
  await expect(panel).toContainText("curl.exe");
  await page.getByRole("tab", { name: "macOS" }).click();
  await expect(panel).toContainText("docker compose up -d");
  await expect(panel.getByRole("button", { name: "Copy" }).first()).toBeVisible();
});

for (const width of [320, 390, 768, 1024, 1440, 1920]) {
  test(`nothing scrolls sideways or is cut off at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("");
    await page.evaluate(() => document.fonts.ready);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    const cut = await page.evaluate(() =>
      [...document.querySelectorAll("main :is(h1, h2, h3, p, li, figure, button, a)")]
        .filter((el) => !el.closest(".marquee, [aria-hidden=true]") && getComputedStyle(el).display !== "none")
        .filter((el) => {
          const r = el.getBoundingClientRect();
          return r.width > 0 && (r.left < -1 || r.right > window.innerWidth + 1);
        })
        .map((el) => (el.textContent ?? "").slice(0, 40)),
    );
    expect(cut).toEqual([]);
  });
}

test("a screenshot in the docs opens full size and closes with Escape", async ({ page }) => {
  await page.goto("docs/tour/");
  await page.getByRole("button", { name: /Sessions screen.*Open full size/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  const full = await dialog.locator("img").evaluate((img: HTMLImageElement) => img.getBoundingClientRect().width);
  expect(full).toBeGreaterThan(1000);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

test("the theme button and the language button fit the header on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByRole("button", { name: "Switch to light theme" })).toBeVisible();
});
