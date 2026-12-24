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
 * AC-14 (SRS section 13): share a session that contains a planted API key, accepting the secret check's suggestion.
 * The key is listed before export, and it does not appear anywhere in the package file.
 */
test("AC-14: a planted key is listed and is in no file of the package", async ({ page }) => {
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
    // The watcher re-reads the file; the check is made on the session as the server has it now.
    await expect
      .poll(
        async () => {
          const answer = await page.request.get(`/api/sessions/${key}/share/check`);
          const check = (await answer.json()) as { hits?: { shown: string }[] };
          if (check.hits === undefined)
            throw new Error(`the check answered ${String(answer.status())}: ${JSON.stringify(check)}`);
          return check.hits.some((hit) => hit.shown.endsWith(planted.slice(-4)));
        },
        { timeout: 30_000, message: "the planted key was not listed" },
      )
      .toBe(true);
    const listed = await (await page.request.get(`/api/sessions/${key}/share/check`)).text();
    expect(listed, "the check shows it masked").not.toContain(planted);

    const origin = new URL(env("TETHER_E2E_URL")).origin;
    const response = await page.request.post(`/api/sessions/${key}/share`, {
      data: { shared_by: "Acceptance" },
      headers: { origin },
    });
    expect(response.status()).toBe(200);
    const files = unzip(await response.body());
    expect([...files.keys()][0]).toBe("manifest.json");
    for (const [name, content] of files) expect(content.includes(planted), `${name} holds the key`).toBe(false);
    expect(files.get("session.uir.json")?.includes("[hidden by sharer]")).toBe(true);
  } finally {
    writeFileSync(path, original);
  }
});
