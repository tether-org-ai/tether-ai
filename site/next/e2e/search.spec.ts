import { expect, test, type Page } from "@playwright/test";

const dialog = (page: Page) => page.getByRole("dialog", { name: "Search the docs" });
const input = (page: Page) => page.getByRole("combobox", { name: "Search the docs" });

async function openSearch(page: Page, keys = "Control+k") {
  await page.goto("docs/");
  // The button appears once the page is running; only then does the shortcut work.
  await expect(page.getByRole("button", { name: "Search" })).toBeVisible();
  await page.keyboard.press(keys);
  await expect(input(page)).toBeFocused();
}

for (const keys of ["Control+k", "Meta+k"]) {
  test(`${keys} opens search with the cursor in the box, and Escape closes it`, async ({ page }) => {
    await openSearch(page, keys);
    await page.keyboard.press("Escape");
    await expect(dialog(page)).toBeHidden();
  });
}

test("finds a docs page and highlights the match, without any outside request", async ({ page }) => {
  const hosts = new Set<string>();
  page.on("request", (request) => hosts.add(new URL(request.url()).hostname));
  await openSearch(page);
  await input(page).fill("profiles");
  await expect(dialog(page).getByRole("option").first()).toContainText("Documentation");
  await expect(dialog(page).locator("mark").first()).toContainText(/profiles/i);
  await expect(dialog(page).getByRole("listbox")).not.toContainText("Edit this page");
  expect([...hosts]).toEqual(["127.0.0.1"]);
});

test("leaves the home page out of the results", async ({ page }) => {
  await openSearch(page);
  // "flaky" is a word of the home page's illustrations, and of no docs page.
  await input(page).fill("flaky");
  await expect(dialog(page).getByRole("status")).toHaveText('No results for "flaky"');
  await expect(dialog(page).getByRole("option")).toHaveCount(0);
});

test("arrow keys and Enter open a result", async ({ page }) => {
  await openSearch(page);
  await input(page).fill("profiles");
  const options = dialog(page).getByRole("option");
  await expect(options.first()).toHaveAttribute("aria-selected", "true");
  const count = await options.count();
  for (let i = 1; i < count; i++) await page.keyboard.press("ArrowDown");
  await expect(options.nth(count - 1)).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("Enter");
  await expect(dialog(page)).toBeHidden();
  await expect(page).toHaveURL(/\/tether-ai\/docs\/(#start)?$/);
});

test("the search dialog passes axe", async ({ page }) => {
  const { default: AxeBuilder } = await import("@axe-core/playwright");
  await openSearch(page);
  await input(page).fill("profiles");
  await expect(dialog(page).getByRole("option").first()).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`)).toEqual([]);
});
