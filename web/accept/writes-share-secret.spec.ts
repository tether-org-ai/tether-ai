import { appendFileSync, readFileSync, writeFileSync } from "node:fs";
import { inflateRawSync } from "node:zlib";

import { expect, test } from "@playwright/test";

import { UNIQUE_SESSION } from "./fixture-facts";
import { env, sessionKeyOf, signIn, transcriptPath } from "./helpers";

/** The files of a zip, by name. Enough of the format for the stored and deflated entries Tether.ai writes. */
function unzip(bytes: Buffer): Map<string, Buffer> {
  const files = new Map<string, Buffer>();
  let end = bytes.length - 22;
  while (end >= 0 && bytes.readUInt32LE(end) !== 0x06054b50) end -= 1;
  const count = bytes.readUInt16LE(end + 10);
  let at = bytes.readUInt32LE(end + 16);
  for (let i = 0; i < count; i += 1) {
    const method = bytes.readUInt16LE(at + 10);
    const size = bytes.readUInt32LE(at + 20);
    const nameLength = bytes.readUInt16LE(at + 28);
    const extraLength = bytes.readUInt16LE(at + 30);
    const commentLength = bytes.readUInt16LE(at + 32);
    const local = bytes.readUInt32LE(at + 42);
    const name = bytes.subarray(at + 46, at + 46 + nameLength).toString("utf8");
    const data = local + 30 + bytes.readUInt16LE(local + 26) + bytes.readUInt16LE(local + 28);
    const body = bytes.subarray(data, data + size);
    files.set(name, method === 8 ? inflateRawSync(body) : Buffer.from(body));
    at += 46 + nameLength + extraLength + commentLength;
  }
  return files;
}

/**
 * AC-14 (SRS section 13): share a session that contains a planted API key, typing that key as text to hide.
 * How often it was found is shown before export, and it does not appear anywhere in the package file.
 */
test("AC-14: a planted key is counted and is in no file of the package", async ({ page }) => {
  await signIn(page);
  const planted = `sk-ant-api03-ACCEPT${String(Date.now())}abcdefABCDEF0123456789`;
  const path = transcriptPath(env("TETHER_E2E_HOME"), UNIQUE_SESSION);
  const original = readFileSync(path);
  try {
    appendFileSync(
      path,
      `${JSON.stringify({
        type: "user",
        uuid: "planted-for-ac-14",
        sessionId: UNIQUE_SESSION,
        timestamp: "2099-01-01T00:00:00Z",
        message: { role: "user", content: `please use ${planted} for the call` },
      })}\n`,
    );
    const key = await sessionKeyOf(page, UNIQUE_SESSION);
    const origin = new URL(env("TETHER_E2E_URL")).origin;
    // The watcher re-reads the file; the count is made on the session as the server has it now.
    await expect
      .poll(
        async () => {
          const answer = await page.request.post(`/api/sessions/${key}/share/find`, {
            data: { texts: [planted] },
            headers: { origin },
          });
          const { found } = (await answer.json()) as { found?: { conversation: number; left: number }[] };
          if (found === undefined) throw new Error(`the count answered ${String(answer.status())}`);
          return [found[0]?.conversation, found[0]?.left];
        },
        { timeout: 30_000, message: "the planted key was not found" },
      )
      .toEqual([1, 0]);

    await page.goto(`/sessions/${key}`);
    await page.getByRole("button", { name: "Share", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Share this session" });
    await dialog.getByLabel("Shared as").fill("Acceptance");
    await dialog.getByLabel("Text to hide (optional)").fill(planted);
    await dialog.getByRole("button", { name: "Find this text" }).click();
    await expect(dialog.getByRole("listitem")).toContainText("1 in the conversation");
    const sent = page.waitForResponse((answer) => answer.url().endsWith(`/api/sessions/${key}/share`));
    const download = page.waitForEvent("download");
    await dialog.getByRole("button", { name: "Proceed" }).click();
    expect((await sent).status()).toBe(200);
    const files = unzip(readFileSync(await (await download).path()));
    expect([...files.keys()][0]).toBe("manifest.json");
    for (const [name, content] of files) expect(content.includes(planted), `${name} holds the key`).toBe(false);
    expect(files.get("session.uir.json")?.includes("[hidden by sharer]")).toBe(true);
  } finally {
    writeFileSync(path, original);
  }
});
