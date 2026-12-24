import { expect, test, type Page } from "@playwright/test";

import { CODEX_SESSION, EXPORT_SESSIONS } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { change, env, messages, post, profileOf, sessionKeyOf, sessions, signIn, undo } from "./helpers";

/** What the person and the agent said, without tool calls and thinking. */
async function said(page: Page, key: string): Promise<string[]> {
  return (await messages(page, key)).flatMap((m) =>
    m.blocks.flatMap((b) => (b.type === "text" && b.text ? [b.text] : [])),
  );
}

/**
 * AC-8 (SRS section 13): send three sessions from Claude Code to Codex, and one back. The target lists each one with
 * what was said, and the preview says what is left out. That it resumes and remembers needs the agents, so it is on the
 * manual list.
 */
for (const [from, to, id] of [
  ...EXPORT_SESSIONS.map((session) => ["claude", "codex", session] as const),
  ["codex", "claude", CODEX_SESSION] as const,
]) {
  test(`AC-8: session ${id.slice(0, 8)} goes from ${from} to ${to} and undo takes it back`, async ({ page }) => {
    await signIn(page);
    const home = env("TETHER_E2E_HOME");
    const before = await hashTree(home);
    const key = await sessionKeyOf(page, id);
    const target = await profileOf(page, to);
    const known = new Set((await sessions(page)).map((session) => session.key));

    const plan = await post(page, "/api/plans/transfer", { session: key, target });
    expect(plan.status, JSON.stringify(plan.json)).toBe(200);
    expect((plan.json as { warnings: string[] }).warnings.join(" ")).toContain("stays as it is");
    expect(await hashTree(home), "a preview writes nothing").toEqual(before);
    const operation = await change(page, "transfer", { session: key, target });

    const sent = (await sessions(page)).filter((session) => !known.has(session.key));
    expect(sent.map((session) => session.agent)).toEqual([to]);
    const original = await said(page, key);
    const carried = new Set(await said(page, sent[0]?.key ?? ""));
    expect(original.filter((text) => carried.has(text)).length, "what was said came along").toBeGreaterThan(0);

    await undo(page, operation);
    expect(await hashTree(home)).toEqual(before);
  });
}
