import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import {
  ANTIGRAVITY_NO_TRANSCRIPT,
  ANTIGRAVITY_SESSION,
  CODEX_SESSION,
  CURSOR_CHAT,
  CURSOR_CHAT_TITLE,
  CURSOR_CLI_SESSION,
  CURSOR_CLI_TEXTS,
  EXPORT_SESSIONS,
  OPENCODE_SESSION,
} from "./fixture-facts";
import { env, openCodeRows, rolloutPath, sessionKeyOf, sessions, signIn, transcriptPath } from "./helpers";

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

/** The typed prompts and the replies of a Codex rollout, read here without the server (docs/formats/codex.md). */
function expectedCodexTexts(rollout: string): string[] {
  interface Line {
    type: string;
    metadata?: { user_input_order?: number };
    payload?: { type?: string; role?: string; content?: { text?: string }[] };
  }
  return readFileSync(rollout, "utf8")
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as Line)
    .filter(({ type, payload }) => type === "response_item" && payload?.type === "message")
    .filter(({ payload, metadata }) => payload?.role === "assistant" || metadata?.user_input_order !== undefined)
    .flatMap(({ payload }) => (payload?.content ?? []).map((part) => part.text ?? ""))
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

test("AC-3: a Codex session exports with its prompts and replies, in order", async ({ page }) => {
  await signIn(page);
  const expected = expectedCodexTexts(rolloutPath(env("TETHER_E2E_HOME"), CODEX_SESSION));
  expect(expected.length, "the rollout has text to export").toBeGreaterThan(1);
  const markdown = await exportMarkdown(page, await sessionKeyOf(page, CODEX_SESSION));
  let from = 0;
  for (const [index, text] of expected.entries()) {
    const at = markdown.indexOf(text, from);
    expect(at, `part ${String(index + 1)} of ${String(expected.length)} is there`).toBeGreaterThanOrEqual(0);
    from = at + text.length;
  }
});

/** The prompts and replies of an OpenCode session, read here without the server (docs/formats/opencode.md): a reply's
 * parts are in the message, or in rows of their own. */
function expectedOpenCodeTexts(home: string, session: string): string[] {
  interface Data {
    text?: string;
    content?: { type: string; text?: string }[];
  }
  const parts = openCodeRows(
    home,
    "SELECT message_id, data FROM session_part WHERE session_id = ? AND type = 'text' ORDER BY ordinal",
    session,
  );
  return openCodeRows(home, "SELECT id, type, data FROM session_message WHERE session_id = ? ORDER BY seq", session)
    .filter(({ type }) => type === "user" || type === "assistant")
    .flatMap(({ id, data }) => {
      const message = JSON.parse(String(data)) as Data;
      const own = parts.filter((part) => part.message_id === id).map((part) => JSON.parse(String(part.data)) as Data);
      const inside = (message.content ?? []).filter((part) => part.type === "text");
      return [message, ...(own.length > 0 ? own : inside)].map((part) => part.text ?? "");
    })
    .map((text) => text.replace(/^\n+|\n+$/g, ""))
    .filter((text) => text.trim() !== "");
}

test("AC-3: an OpenCode session exports with its prompts and replies, in order", async ({ page }) => {
  await signIn(page);
  const expected = expectedOpenCodeTexts(env("TETHER_E2E_HOME"), OPENCODE_SESSION);
  expect(expected.length, "the session has text to export").toBeGreaterThan(1);
  const markdown = await exportMarkdown(page, await sessionKeyOf(page, OPENCODE_SESSION));
  let from = 0;
  for (const [index, text] of expected.entries()) {
    const at = markdown.indexOf(text, from);
    expect(at, `part ${String(index + 1)} of ${String(expected.length)} is there`).toBeGreaterThanOrEqual(0);
    from = at + text.length;
  }
});

/** The prompts and replies of a Cursor chat, from the text mirror the app keeps of it (docs/formats/cursor.md). */
function expectedCursorTexts(home: string, chat: string): string[] {
  const mirror = join(home, ".cursor", "projects", "home-user-p", "agent-transcripts", chat, `${chat}.jsonl`);
  return readFileSync(mirror, "utf8")
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as { message?: { content: { text?: string }[] } })
    .flatMap(({ message }) => message?.content.map((part) => part.text ?? "") ?? [])
    .map((text) => text.replace(/<\/?user_query>/g, "").trim())
    .filter(Boolean);
}

test("AC-3: a Cursor chat and a Cursor CLI session export with their prompts and replies, in order", async ({
  page,
}) => {
  await signIn(page);
  const chats = await sessions(page, { agent: "cursor" });
  const chat = chats.find((session) => session.title === CURSOR_CHAT_TITLE);
  expect(chat, "the chat is listed").toBeDefined();
  const expected = [
    { key: chat?.key ?? "", texts: expectedCursorTexts(env("TETHER_E2E_HOME"), CURSOR_CHAT) },
    { key: await sessionKeyOf(page, CURSOR_CLI_SESSION), texts: [...CURSOR_CLI_TEXTS] },
  ];
  for (const { key, texts } of expected) {
    expect(texts.length, "there is text to export").toBeGreaterThan(1);
    const markdown = await exportMarkdown(page, key);
    let from = 0;
    for (const text of texts) {
      const at = markdown.indexOf(text, from);
      expect(at, `"${text}" is there, after the one before`).toBeGreaterThanOrEqual(0);
      from = at + text.length;
    }
  }
});

/** What was said in an Antigravity conversation, from the transcript it writes (docs/formats/antigravity.md). */
function expectedAntigravityTexts(home: string, conversation: string): string[] {
  const transcript = join(home, ".gemini", "antigravity", "brain", conversation, ".system_generated", "logs");
  return readFileSync(join(transcript, "transcript_full.jsonl"), "utf8")
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line) as { type: string; content?: string })
    .filter(({ type }) => type === "USER_INPUT" || type === "PLANNER_RESPONSE")
    .map(({ type, content = "" }) =>
      (type === "USER_INPUT"
        ? (/<USER_REQUEST>([^]*?)<\/USER_REQUEST>/.exec(content)?.[1] ?? content)
        : content
      ).trim(),
    )
    .filter(Boolean);
}

test("AC-16: an Antigravity conversation exports with its prompts and replies, in order", async ({ page }) => {
  await signIn(page);
  const expected = expectedAntigravityTexts(env("TETHER_E2E_HOME"), ANTIGRAVITY_SESSION);
  expect(expected.length, "the conversation has text to export").toBeGreaterThan(1);
  const markdown = await exportMarkdown(page, await sessionKeyOf(page, ANTIGRAVITY_SESSION));
  let from = 0;
  for (const text of expected) {
    const at = markdown.indexOf(text, from);
    expect(at, `"${text}" is there, after the one before`).toBeGreaterThanOrEqual(0);
    from = at + text.length;
  }
});

test("AC-16: a conversation whose content cannot be read says so, and keeps its title and date", async ({ page }) => {
  await signIn(page);
  const found = (await sessions(page, { agent: "antigravity" })).find((s) => s.title === ANTIGRAVITY_NO_TRANSCRIPT);
  expect(found, "it is listed by its title").toBeDefined();
  await page.goto(`/sessions/${found?.key ?? ""}`);
  await expect(page.getByText("Content not supported yet", { exact: false }).first()).toBeVisible();
  const detail = (await (await page.request.get(`/api/sessions/${found?.key ?? ""}`)).json()) as {
    project: string | null;
    updated_at: string | null;
  };
  expect([detail.project, detail.updated_at]).not.toContain(null);
});
