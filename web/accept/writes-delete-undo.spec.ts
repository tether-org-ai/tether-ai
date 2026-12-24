import { existsSync } from "node:fs";

import { expect, test } from "@playwright/test";

import { CODEX_SESSION } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { change, env, rolloutPath, sessionKeyOf, signIn, transcriptPath, undo } from "./helpers";

/**
 * AC-6 (SRS section 13): delete a session, then undo. The files are byte-identical to the originals. The first one is
 * listed in Claude Desktop too, so its entry there goes and comes back with it. That a restored session resumes in its
 * agent needs the agent, so it is on the manual list.
 */
const SESSIONS = [
  { name: "Claude", id: "d7afa19a-b296-4261-aa15-53e5ff43b65e", path: transcriptPath },
  { name: "Codex", id: CODEX_SESSION, path: rolloutPath },
];

for (const { name, id, path } of SESSIONS) {
  test(`AC-6: deleting a ${name} session and undoing it leaves every file as it was`, async ({ page }) => {
    await signIn(page);
    const home = env("TETHER_E2E_HOME");
    const before = await hashTree(home);
    const key = await sessionKeyOf(page, id);
    const file = path(home, id);

    const operation = await change(page, "delete", { session: key });

    expect(existsSync(file), "the file is gone after the delete").toBe(false);
    await undo(page, operation);
    expect(await hashTree(home)).toEqual(before);
    await expect
      .poll(async () => (await page.request.get(`/api/sessions/${key}`)).status(), {
        message: "the session is listed again",
      })
      .toBe(200);
  });
}
