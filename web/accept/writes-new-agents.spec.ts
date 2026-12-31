import { expect, test } from "@playwright/test";

import { CURSOR_CHAT_TITLE } from "./fixture-facts";
import { change, env, homeState, messages, post, profileOf, sessions, signIn, undo } from "./helpers";

/**
 * AC-17 (SRS section 13), where a write spike failed or was not run: Cursor's chats offer no write that would need it,
 * nothing can be sent into them, and a handoff goes on in another agent.
 */
test("AC-17: a Cursor chat offers only what works, and a handoff goes on in Claude Code", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const before = await homeState(home);
  const chats = await sessions(page, { agent: "cursor" });
  const key = chats.find((session) => session.title === CURSOR_CHAT_TITLE)?.key ?? "";
  const detail = (await (await page.request.get(`/api/sessions/${key}`)).json()) as { changes: string[] };
  expect(detail.changes).toEqual([]);

  const claude = (await sessions(page, { agent: "claude" }))[0]?.key;
  const refused = await post(page, "/api/plans/transfer", { session: claude, target: await profileOf(page, "cursor") });
  expect(refused.status, JSON.stringify(refused.json)).toBeGreaterThanOrEqual(400);
  expect(await homeState(home)).toEqual(before);

  const known = new Set((await sessions(page)).map((session) => session.key));
  const operation = await change(page, "handoff", { session: key, target: await profileOf(page, "claude") });

  const made = (await sessions(page)).filter((session) => !known.has(session.key));
  expect(made.map((session) => session.agent)).toEqual(["claude"]);
  expect((await messages(page, made[0]?.key ?? "")).flatMap((m) => m.blocks.map((b) => b.text))).toEqual([
    expect.stringContaining("# Handoff"),
  ]);
  await undo(page, operation);
  expect(await homeState(home)).toEqual(before);
});
