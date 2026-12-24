import { execSync, spawnSync } from "node:child_process";
import { appendFileSync, existsSync, readFileSync, statSync, utimesSync, writeFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

import { UNIQUE_SESSION } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { env, post, sessionKeyOf, signIn, transcriptPath } from "./helpers";

/** What `tether` ends with at the point of TETHER_FAULT (`engine/faults.py`). */
const CRASHED = 70;

test("AC-10: a change cut off halfway is put back when Tether.ai starts again", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const before = await hashTree(home);
  const key = await sessionKeyOf(page, UNIQUE_SESSION);
  const transcript = transcriptPath(home, UNIQUE_SESSION);

  const crashed = spawnSync(`${env("TETHER_E2E_CRASH_CLI")} delete ${key} --yes`, { shell: true, encoding: "utf8" });

  expect(crashed.status, crashed.stderr).toBe(CRASHED);
  expect(existsSync(transcript), "the process died after it removed the transcript").toBe(false);
  spawnSync(env("TETHER_E2E_RECOVER"), { shell: true, encoding: "utf8" });
  expect(await hashTree(home)).toEqual(before);
  const history = execSync(`${env("TETHER_E2E_CLI")} history --json`, { encoding: "utf8" });
  expect(history).toContain("rolled_back");
});

test("AC-10: a session its agent is writing to is not changed", async ({ page }) => {
  await signIn(page);
  const home = env("TETHER_E2E_HOME");
  const key = await sessionKeyOf(page, UNIQUE_SESSION);
  const transcript = transcriptPath(home, UNIQUE_SESSION);
  const original = readFileSync(transcript);
  const { atime, mtime } = statSync(transcript);
  try {
    appendFileSync(transcript, "\n");
    const written = await hashTree(home);

    const plan = await post(page, "/api/plans/delete", { session: key });
    expect((plan.json as { cautions: string[] }).cautions.join(" "), "the preview says so").toContain(
      "last 10 seconds",
    );
    const refused = await post(page, `/api/plans/${(plan.json as { id: string }).id}/apply`, {});

    expect(refused.status, JSON.stringify(refused.json)).toBe(409);
    expect((refused.json as { code: string }).code).toBe("LIVE_TARGET");
    expect(await hashTree(home)).toEqual(written);
  } finally {
    writeFileSync(transcript, original);
    utimesSync(transcript, atime, mtime);
  }
});
