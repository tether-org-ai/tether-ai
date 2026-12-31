import { expect, test } from "@playwright/test";

import { EXPORT_SESSIONS } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { env, messages, profileOf, sessionKeyOf, sessions, signIn } from "./helpers";

/**
 * FR-SES-12: a session is handed over with a short brief, from the page to the new session and back. The brief is
 * changed in the dialog, the new session has it as its one message, and Undo leaves the home as it was.
 */
test("a short brief starts a new session, and undo removes it", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const before = await hashTree(home);
  const known = new Set((await sessions(page)).map((session) => session.key));
  await page.goto(`/sessions/${await sessionKeyOf(page, EXPORT_SESSIONS[0])}`);

  await page.getByRole("button", { name: "Send to another agent" }).click();
  await page.getByRole("radio", { name: "Short brief" }).check();
  await page.getByRole("combobox", { name: "Send to" }).selectOption(await profileOf(page, "codex"));
  const brief = page.getByLabel("Brief", { exact: true });
  await expect(brief).toHaveValue(/^# Handoff/);
  await brief.fill("Go on with the accepted work.");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByRole("region", { name: "Go on from here" })).toContainText(" && codex resume ");
  expect(await hashTree(home), "a preview writes nothing").toEqual(before);
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText(/^Session sent/)).toBeVisible();

  const made = (await sessions(page)).filter((session) => !known.has(session.key));
  expect(made.map((session) => session.agent)).toEqual(["codex"]);
  const said = await messages(page, made[0]?.key ?? "");
  expect(said.map((m) => m.blocks.map((b) => b.text))).toEqual([["Go on with the accepted work."]]);

  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText("The new session is removed")).toBeVisible();
  expect(await hashTree(home)).toEqual(before);
});
