import { expect, test, type Page } from "@playwright/test";

import {
  ANTIGRAVITY_SESSION,
  CODEX_SESSION,
  CURSOR_CLI_SESSION,
  EXPORT_SESSIONS,
  OPENCODE_SESSION,
} from "./fixture-facts";
import { change, env, homeState, messages, post, profileOf, sessionKeyOf, sessions, signIn, undo } from "./helpers";

/** What the person and the agent said, without tool calls and thinking. */
async function said(page: Page, key: string): Promise<string[]> {
  return (await messages(page, key)).flatMap((m) =>
    m.blocks.flatMap((b) => (b.type === "text" && b.text ? [b.text] : [])),
  );
}

/**
 * AC-8 and AC-17 (SRS section 13): send three sessions from Claude Code to Codex, and one back; then one each way for
 * OpenCode, the Cursor CLI and Antigravity. The target lists each one with
 * what was said, and the preview says what is left out. That it resumes and remembers needs the agents, so it is on the
 * manual list.
 */
for (const [criterion, from, to, id] of [
  ...EXPORT_SESSIONS.map((session) => ["AC-8", "claude", "codex", session] as const),
  ["AC-8", "codex", "claude", CODEX_SESSION] as const,
  ["AC-17", "claude", "opencode", EXPORT_SESSIONS[1]] as const,
  ["AC-17", "claude", "cursor-cli", EXPORT_SESSIONS[1]] as const,
  ["AC-17", "opencode", "claude", OPENCODE_SESSION] as const,
  ["AC-17", "cursor-cli", "claude", CURSOR_CLI_SESSION] as const,
  ["AC-17", "claude", "antigravity", EXPORT_SESSIONS[1]] as const,
  ["AC-17", "claude", "antigravity-cli", EXPORT_SESSIONS[1]] as const,
  ["AC-17", "antigravity", "claude", ANTIGRAVITY_SESSION] as const,
]) {
  test(`${criterion}: session ${id.slice(0, 8)} goes from ${from} to ${to} and undo takes it back`, async ({
    page,
  }) => {
    await signIn(page);
    const home = env("TETHER_E2E_HOME");
    const before = await homeState(home);
    const key = await sessionKeyOf(page, id);
    const target = await profileOf(page, to);
    const known = new Set((await sessions(page)).map((session) => session.key));

    const plan = await post(page, "/api/plans/transfer", { session: key, target });
    expect(plan.status, JSON.stringify(plan.json)).toBe(200);
    expect((plan.json as { warnings: string[] }).warnings.join(" ")).toContain("stays as it is");
    expect(await homeState(home), "a preview writes nothing").toEqual(before);
    const operation = await change(page, "transfer", { session: key, target });

    const sent = (await sessions(page)).filter((session) => !known.has(session.key));
    expect(sent.map((session) => session.agent)).toEqual([to]);
    const original = await said(page, key);
    const carried = new Set(await said(page, sent[0]?.key ?? ""));
    expect(original.filter((text) => carried.has(text)).length, "what was said came along").toBeGreaterThan(0);

    await undo(page, operation);
    expect(await homeState(home)).toEqual(before);
  });
}
