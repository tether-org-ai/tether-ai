import { readFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

import { EXPORT_SESSIONS } from "./fixture-facts";
import { env, sessionKeyOf, signIn, transcriptPath } from "./helpers";

/**
 * AC-3 (SRS section 13): export three sessions to Markdown. Every user and assistant message is present, in order.
 *
 * The expected text comes from the transcript itself, read here without the server: the active path is the chain of
 * links back from the newest user or assistant record, `parentUuid`, or `logicalParentUuid` where a compaction cut the
 * chain (docs/formats/claude.md). On it, every text part of a user record (not `isMeta` or `isCompactSummary`: that is
 * text Claude Code injects) and of an assistant record.
 */
interface Entry {
  type?: string;
  uuid?: string;
  parentUuid?: string | null;
  logicalParentUuid?: string;
  isCompactSummary?: boolean;
  timestamp?: string;
  isMeta?: boolean;
  message?: { content?: string | { type: string; text?: string }[] };
}

function expectedTexts(transcript: string): string[] {
  const entries = readFileSync(transcript, "utf8")
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as Entry);
  const byId = new Map(entries.filter((e) => e.uuid).map((e) => [e.uuid, e]));
  const messages = entries
    .map((entry, index) => ({ entry, index }))
    .filter(({ entry }) => (entry.type === "user" || entry.type === "assistant") && entry.message);
  const time = (e: Entry) => (e.timestamp ? Date.parse(e.timestamp) : -Infinity);
  const leaf = messages.reduce((best, next) =>
    time(next.entry) > time(best.entry) || (time(next.entry) === time(best.entry) && next.index > best.index)
      ? next
      : best,
  ).entry;
  const chain: Entry[] = [];
  const seen = new Set<string>();
  const parentOf = (e: Entry) => byId.get(e.parentUuid ?? e.logicalParentUuid ?? "");
  for (let at: Entry | undefined = leaf; at?.uuid && !seen.has(at.uuid); at = parentOf(at)) {
    chain.unshift(at);
    seen.add(at.uuid);
  }
  return chain
    .filter((e) => (e.type === "user" || e.type === "assistant") && !e.isMeta && !e.isCompactSummary)
    .flatMap((e) => {
      const content = e.message?.content;
      if (typeof content === "string") return [content];
      return (content ?? []).filter((part) => part.type === "text").map((part) => part.text ?? "");
    })
    .map((text) => text.replace(/^\n+|\n+$/g, ""))
    .filter((text) => text.trim() !== "");
}

async function exportMarkdown(page: Page, key: string): Promise<string> {
  await page.goto(`/sessions/${key}`);
  await page.getByRole("button", { name: "Export" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: /Markdown/ }).click();
  const file = await (await download).path();
  return readFileSync(file, "utf8");
}

test("AC-3: three sessions exported to Markdown keep every user and assistant message, in order", async ({ page }) => {
  await signIn(page);
  for (const native of EXPORT_SESSIONS) {
    const expected = expectedTexts(transcriptPath(env("TETHER_E2E_HOME"), native));
    expect(expected.length, `${native} has text to export`).toBeGreaterThan(2);
    const markdown = await exportMarkdown(page, await sessionKeyOf(page, native));
    let from = 0;
    for (const [index, text] of expected.entries()) {
      const at = markdown.indexOf(text, from);
      expect(
        at,
        `${native}: part ${String(index + 1)} of ${String(expected.length)} is there, after the one before`,
      ).toBeGreaterThanOrEqual(0);
      from = at + text.length;
    }
  }
});
