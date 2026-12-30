import { expect, test, type Page } from "@playwright/test";

import { CODEX_SESSION, CURSOR_CLI_SESSION, EXPORT_SESSIONS, OPENCODE_SESSION } from "./fixture-facts";
import { change, env, homeState, messages, sessionKeyOf, sessions, signIn, undo } from "./helpers";

const SHORTENED = "[Output removed with Tether.ai to make this session smaller.]";

/** Fork, check that the original is as it was, look at the fork, and undo. `mayChange`: files every session shares. */
async function forkAndUndo(
  page: Page,
  params: { session: string; trim_outputs?: string[]; remove?: string[] },
  mayChange: string[],
  look: (fork: string) => Promise<void>,
): Promise<void> {
  const home = env("TETHER_E2E_HOME");
  const before = await homeState(home);
  const known = new Set((await sessions(page)).map((session) => session.key));

  const operation = await change(page, "fork", { ...params, title: "Accepted fork" });

  const after = await homeState(home);
  expect([...before].filter(([path, hash]) => after.get(path) !== hash).map(([path]) => path)).toEqual(mayChange);
  const fork = (await sessions(page)).find((session) => !known.has(session.key));
  expect(fork?.title).toBe("Accepted fork");
  await look(fork?.key ?? "");
  await undo(page, operation);
  expect(await homeState(home)).toEqual(before);
}

/**
 * AC-7 (SRS section 13): fork without a large tool output (Claude Code) and without a message (Codex, whose fixtures have
 * no tool output). The original is unchanged. That a fork resumes needs the agents, so it is on the manual list.
 */
test("AC-7: a Claude Code fork leaves out the largest tool output", async ({ page }) => {
  await signIn(page);
  const key = await sessionKeyOf(page, EXPORT_SESSIONS[1]);
  const outputs = (await messages(page, key)).flatMap((m) => m.blocks).filter((b) => b.type === "tool_result");
  const size = (output: unknown) => JSON.stringify(output ?? "").length;
  const call = outputs.sort((a, b) => size(b.output) - size(a.output))[0]?.call_id ?? "";
  expect(call, "the session has a tool output").not.toBe("");

  await forkAndUndo(page, { session: key, trim_outputs: [call] }, [], async (fork) => {
    const left = (await messages(page, fork)).flatMap((m) => m.blocks);
    expect(left.filter((b) => b.type === "tool_result" && b.call_id === call).map((b) => b.output)).toEqual([
      SHORTENED,
    ]);
  });
});

test("AC-7: a Codex fork leaves out a message", async ({ page }) => {
  await signIn(page);
  const key = await sessionKeyOf(page, CODEX_SESSION);
  const spoken = (await messages(page, key)).filter((m) => m.blocks.some((b) => b.type === "text"));
  const last = spoken.at(-1);
  expect(spoken.length, "the session has more than one message").toBeGreaterThan(1);

  // Codex keeps the names of all sessions in one file, which gains a line.
  const names = [".codex/session_index.jsonl"];
  await forkAndUndo(page, { session: key, remove: [last?.id ?? ""] }, names, async (fork) => {
    const left = (await messages(page, fork)).filter((m) => m.blocks.some((b) => b.type === "text"));
    expect(left).toHaveLength(spoken.length - 1);
  });
});

/** OpenCode keeps sessions in a database and Cursor CLI each in its own: the fork has one message less. */
for (const [name, id, mayChange] of [
  ["OpenCode", OPENCODE_SESSION, [".local/share/opencode/opencode.db"]],
  ["Cursor CLI", CURSOR_CLI_SESSION, [".grok/agent-host/data.sqlite"]],
] as const) {
  test(`AC-17: a ${name} fork leaves out a message`, async ({ page }) => {
    await signIn(page);
    const key = await sessionKeyOf(page, id);
    const spoken = (await messages(page, key)).filter((m) => m.blocks.some((b) => b.type === "text"));
    const last = spoken.at(-1);
    expect(spoken.length, "the session has more than one message").toBeGreaterThan(1);

    await forkAndUndo(page, { session: key, remove: [last?.id ?? ""] }, [...mayChange], async (fork) => {
      const left = (await messages(page, fork)).filter((m) => m.blocks.some((b) => b.type === "text"));
      expect(left).toHaveLength(spoken.length - 1);
    });
  });
}
