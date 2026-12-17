import { expect, test } from "@playwright/test";

import { UNIQUE_MESSAGE, UNIQUE_PHRASE, UNIQUE_SESSION } from "./fixture-facts";
import { sessionKeyOf, signIn } from "./helpers";

/**
 * AC-2 (SRS section 13): search a phrase that exists in only one message body. That session is the first result, in
 * under 500 ms, and opens at the matching message.
 */
test("AC-2: a phrase found in one message finds its session first, fast, and opens at that message", async ({
  page,
}) => {
  await signIn(page);
  const key = await sessionKeyOf(page, UNIQUE_SESSION);

  // The API on a warm index: the first request warms it, the second is timed.
  await page.request.get(`/api/search?q=${UNIQUE_PHRASE}`);
  const started = performance.now();
  const response = await page.request.get(`/api/search?q=${UNIQUE_PHRASE}`);
  const elapsed = performance.now() - started;
  expect(response.ok()).toBe(true);
  expect(elapsed, "search answered in under 500 ms").toBeLessThan(500);

  await page.goto("/search");
  const box = page.getByRole("searchbox", { name: "Search sessions" });
  await box.fill(UNIQUE_PHRASE);
  await box.press("Enter");
  const results = page.getByRole("region", { name: "Results" });
  const first = results.getByRole("article").first();
  await expect(first.getByRole("link").first()).toHaveAttribute("href", `/sessions/${key}`);

  // The hit (not the session title) opens the viewer at the message.
  await first.getByRole("link").filter({ hasText: UNIQUE_PHRASE }).click();
  await expect(page).toHaveURL(new RegExp(`/sessions/${key}\\?m=${UNIQUE_MESSAGE}`));
  const message = page.locator(`article[data-message-id="${UNIQUE_MESSAGE}"]`);
  await expect(message).toHaveAttribute("data-highlighted", "true");
  await expect(message).toContainText(UNIQUE_PHRASE);
  await expect(message).toBeInViewport();
});
