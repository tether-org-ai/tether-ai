import { test } from "@playwright/test";

import { expectFixtureSessionsListed } from "./helpers";

/**
 * AC-1 (SRS section 13): run Tether.ai on the fixture machine. Every fixture session is listed with the right agent and
 * account, and the count matches the files on disk. The count on disk is taken independently of the server, by
 * listing the transcript files.
 */
test("AC-1: every Claude session on disk is listed, with its agent and account", async ({ page }) => {
  await expectFixtureSessionsListed(page);
});
