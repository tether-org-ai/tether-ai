import { lstatSync, mkdirSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { hashTree } from "./hash-tree";
import { env, post, signIn, waitForScan } from "./helpers";

const SESSION = "77777777-7777-4777-8777-777777777777";
const SECOND = "claude:~/.claude-work";

/** A second Claude Code profile with one session, last written long ago. */
function addProfile(folder: string): void {
  const project = join(folder, "projects", "-home-me-work");
  mkdirSync(project, { recursive: true });
  writeFileSync(join(folder, "settings.json"), "{}\n");
  const transcript = join(project, `${SESSION}.jsonl`);
  const record = {
    type: "user",
    uuid: "u1",
    sessionId: SESSION,
    cwd: "/home/me/work",
    timestamp: "2026-12-01T10:00:00Z",
    message: { role: "user", content: "A question asked in the work profile" },
  };
  writeFileSync(transcript, `${JSON.stringify(record)}\n`);
  const then = new Date("2026-12-01T10:00:00Z");
  utimesSync(transcript, then, then);
}

/** Read the folders again, so that a profile made or removed under the running server is seen. */
async function reindex(page: Page): Promise<void> {
  const answered = await post(page, "/api/system/index/rebuild", {});
  expect(answered.status).toBe(204);
  await waitForScan(page);
}

async function profileIds(page: Page): Promise<string[]> {
  const { accounts } = (await (await page.request.get("/api/accounts")).json()) as { accounts: { id: string }[] };
  return accounts.map((account) => account.id);
}

/**
 * Shared history (SDD 10.4): two Claude Code profiles come to share one history from the Accounts screen, each then
 * lists the sessions of both, and "Undo" gives each its own back, byte for byte. In a container the guide says that it
 * cannot be done from there, and nothing changes.
 */
test("two Claude Code profiles share one history, then get their own back", async ({ page }) => {
  const home = env("TETHER_E2E_HOME");
  const second = join(home, ".claude-work");
  addProfile(second);
  try {
    await signIn(page);
    await reindex(page);
    await expect.poll(() => profileIds(page), { timeout: 30_000 }).toContain(SECOND);
    const before = await hashTree(home);

    await page.goto("/accounts");
    await page.getByRole("button", { name: "Share history" }).click();
    const guide = page.getByRole("dialog", { name: "Share one history" });
    const preview = guide.getByRole("button", { name: "Preview" });

    if (env("TETHER_E2E_MODE") !== "wheel") {
      await preview.click();
      await expect(guide.getByRole("alert")).toContainText("cannot be set up from Docker");
      expect(await hashTree(home)).toEqual(before);
      return;
    }

    const plan = page.getByRole("dialog", { name: /^Share one history between/ });
    // A change that an earlier test made may still be fresh, which reads as Claude Code running: try again.
    await expect(async () => {
      await preview.click();
      await expect(plan).toBeVisible({ timeout: 5_000 });
    }).toPass({ timeout: 45_000 });
    await plan.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByText("The history is shared")).toBeVisible();

    expect(lstatSync(join(home, ".claude", "projects")).isSymbolicLink()).toBe(true);
    expect(lstatSync(join(second, "projects")).isSymbolicLink()).toBe(true);
    await expect
      .poll(async () => {
        const list = (await (await page.request.get("/api/sessions?archived=true")).json()) as {
          items: { history_profiles: string[] }[];
        };
        return list.items.filter((session) => session.history_profiles.includes(SECOND)).length;
      })
      .toBeGreaterThan(1);

    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText("Put back as it was")).toBeVisible();
    expect(await hashTree(home)).toEqual(before);
  } finally {
    rmSync(second, { recursive: true, force: true });
    await reindex(page);
  }
});
