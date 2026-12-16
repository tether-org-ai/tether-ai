import { expect, test } from "@playwright/test";

import { accountLabels, diskSessionCount, env, listedSessions, signIn } from "./helpers";

/**
 * AC-1 (SRS section 13): run Tether.ai on the fixture machine. Every fixture session is listed with the right agent and
 * account, and the count matches the files on disk. The count on disk is taken independently of the server, by
 * listing the transcript files.
 */
test("AC-1: every Claude session on disk is listed, with its agent and account", async ({ page }) => {
  await signIn(page);
  const onDisk = diskSessionCount(env("TETHER_E2E_HOME"));
  expect(onDisk).toBeGreaterThan(0);

  const labels = await accountLabels(page);
  expect(labels.size).toBeGreaterThan(0);

  const rows = await listedSessions(page);
  expect(rows).toHaveLength(onDisk);
  for (const row of rows) {
    expect(row.agent, `agent of "${row.title}"`).toBe("Claude");
    expect(labels, `account "${row.account}" of "${row.title}" is on /accounts`).toContain(row.account);
  }
});
