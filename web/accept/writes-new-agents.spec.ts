import { expect, test } from "@playwright/test";

import { ANTIGRAVITY_SESSION, CURSOR_CHAT_TITLE } from "./fixture-facts";
import { change, env, homeState, messages, post, profileOf, sessionKeyOf, sessions, signIn, undo } from "./helpers";

/**
 * AC-17 (SRS section 13), where a write spike failed or was not run: Cursor's chats and Antigravity's conversations
 * offer no write that would need it, nothing can be sent into them, and a handoff goes on in another agent.
 */
for (const [name, agent, offered] of [
  ["a Cursor chat", "cursor", []],
  ["an Antigravity conversation", "antigravity", ["delete", "rename"]],
] as const) {
  test(`AC-17: ${name} offers only what works, and a handoff goes on in Claude Code`, async ({ page }) => {
    await signIn(page);
    const home = env("TETHER_E2E_HOME");
    const before = await homeState(home);
    const key =
      agent === "cursor"
        ? ((await sessions(page, { agent })).find((session) => session.title === CURSOR_CHAT_TITLE)?.key ?? "")
        : await sessionKeyOf(page, ANTIGRAVITY_SESSION);
    const detail = (await (await page.request.get(`/api/sessions/${key}`)).json()) as { changes: string[] };
    expect(detail.changes).toEqual([...offered]);

    const claude = (await sessions(page, { agent: "claude" }))[0]?.key;
    const refused = await post(page, "/api/plans/transfer", { session: claude, target: await profileOf(page, agent) });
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
}
