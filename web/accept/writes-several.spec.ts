import { expect, test, type Page } from "@playwright/test";

import { EXPORT_SESSIONS } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { env, finish, post, sessionKeyOf, sessions, signIn } from "./helpers";

/** Tick the three sessions in the list, with the keyboard, and give the bar with what can be done with them. */
async function tickThree(page: Page) {
  const listed = await sessions(page);
  const keys = await Promise.all(EXPORT_SESSIONS.map((id) => sessionKeyOf(page, id)));
  await page.goto("/");
  await page.getByRole("button", { name: "Select sessions" }).click();
  const table = page.getByRole("table", { name: "Sessions" });
  for (const key of keys) {
    const title = listed.find((session) => session.key === key)?.title ?? "";
    await table
      .getByRole("checkbox", { name: `Select ${title}`, exact: true })
      .first()
      .focus();
    await page.keyboard.press("Space");
  }
  const bar = page.getByRole("region", { name: "Selected sessions" });
  await expect(bar.getByRole("status")).toHaveText("3 sessions selected");
  return bar;
}

/** FR-SES-16: what is done to several sessions from the list, each time with one undo that leaves every file as it was. */
test("several sessions are deleted together and come back together", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const before = await hashTree(home);
  const known = (await sessions(page)).length;

  const bar = await tickThree(page);
  await bar.getByRole("button", { name: "Delete" }).click();
  const dialog = page.getByRole("dialog", { name: "Delete 3 sessions" });
  const confirmation = dialog.getByRole("textbox");
  if ((await confirmation.count()) > 0) await confirmation.fill("apply");
  await dialog.getByRole("button", { name: "Apply" }).click();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("The sessions are back")).toBeVisible();

  expect(await hashTree(home)).toEqual(before);
  await expect.poll(async () => (await sessions(page)).length).toBe(known);
});

test("several sessions are sent together, each with its result, and undone together", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const before = await hashTree(home);
  const known = (await sessions(page, { agent: "codex" })).length;

  const bar = await tickThree(page);
  await bar.getByRole("button", { name: "Send to another agent" }).click();
  const chooser = page.getByRole("dialog", { name: "Send these sessions to another agent" });
  await expect(chooser.getByRole("combobox", { name: "Send to" })).toHaveValue(/codex/);
  await chooser.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByText("Will be sent")).toHaveCount(3);
  expect(await hashTree(home), "a preview writes nothing").toEqual(before);

  await page.getByRole("button", { name: "Send 3 sessions" }).click();
  const result = page.getByRole("dialog", { name: "What was sent" });
  await expect(result.getByText("Sent", { exact: true })).toHaveCount(3);
  expect((await sessions(page, { agent: "codex" })).length).toBe(known + 3);
  const { operations } = (await (await page.request.get("/api/operations")).json()) as {
    operations: { batch: string | null }[];
  };
  const batch = operations[0]?.batch ?? "";
  expect(operations.slice(0, 3).map((operation) => operation.batch)).toEqual([batch, batch, batch]);

  await result.getByRole("button", { name: "Close" }).last().click();
  const undone = await post(page, `/api/batches/${batch}/undo`, {});
  expect(undone.status, JSON.stringify(undone.json)).toBe(202);
  await finish(page, (undone.json as { job_id: string }).job_id);
  expect(await hashTree(home)).toEqual(before);
});

test("several sessions are saved as one zip and nothing changes", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const before = await hashTree(home);

  const bar = await tickThree(page);
  await bar.getByRole("button", { name: "Export" }).click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("menuitem", { name: /^Markdown/ }).click(),
  ]);

  expect(download.suggestedFilename()).toMatch(/^tether-sessions-\d{4}-\d{2}-\d{2}\.zip$/);
  expect(await hashTree(home)).toEqual(before);
});
