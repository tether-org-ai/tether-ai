import { expect, test } from "@playwright/test";

import {
  ANTIGRAVITY_CLI_SESSION,
  ANTIGRAVITY_SESSION,
  CODEX_SESSION,
  CURSOR_CLI_SESSION,
  OPENCODE_SESSION,
} from "./fixture-facts";
import { change, env, homeState, sessionKeyOf, signIn, undo } from "./helpers";

/**
 * AC-6 and AC-17 (SRS section 13): delete a session, then undo. The files are byte-identical to the originals. The
 * first one is listed in Claude Desktop too, so its entry there goes and comes back with it. That a restored session
 * resumes in its agent needs the agent, so it is on the manual list.
 */
const SESSIONS = [
  { criterion: "AC-6", name: "Claude", id: "d7afa19a-b296-4261-aa15-53e5ff43b65e" },
  { criterion: "AC-6", name: "Codex", id: CODEX_SESSION },
  { criterion: "AC-17", name: "OpenCode", id: OPENCODE_SESSION },
  { criterion: "AC-17", name: "Cursor CLI", id: CURSOR_CLI_SESSION },
  { criterion: "AC-17", name: "Antigravity", id: ANTIGRAVITY_SESSION },
  { criterion: "AC-17", name: "Antigravity CLI", id: ANTIGRAVITY_CLI_SESSION },
];

for (const { criterion, name, id } of SESSIONS) {
  test(`${criterion}: deleting a ${name} session and undoing it leaves every file as it was`, async ({ page }) => {
    await signIn(page);
    const home = env("TETHER_E2E_HOME");
    const before = await homeState(home);
    const key = await sessionKeyOf(page, id);
    const status = async () => (await page.request.get(`/api/sessions/${key}`)).status();

    const operation = await change(page, "delete", { session: key });

    await expect.poll(status, { message: "the session is gone after the delete" }).toBe(404);
    await undo(page, operation);
    expect(await homeState(home)).toEqual(before);
    await expect.poll(status, { message: "the session is listed again" }).toBe(200);
  });
}
