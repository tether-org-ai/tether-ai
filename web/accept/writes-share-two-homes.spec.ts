import { mkdir } from "node:fs/promises";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { EXPORT_SESSIONS } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { env, sessionKeyOf, sessions, signIn } from "./helpers";

/**
 * AC-13 (SRS section 13): share a Claude Code session from one person's server and add it on another's, in the folder
 * they browse to on the package's page. It is listed there as shared, and nothing changes at the sharer's. Resuming
 * needs Claude Code and is on the manual list.
 */
test("AC-13: a session shared by one person is added by another", async ({ page, browser }) => {
  await signIn(page);
  const sharer = env("TETHER_E2E_HOME");
  const before = await hashTree(sharer);
  const key = await sessionKeyOf(page, EXPORT_SESSIONS[2]);
  const shared = await page.request.post(`/api/sessions/${key}/share`, {
    data: { shared_by: "Dana" },
    headers: { origin: new URL(page.url()).origin },
  });
  expect(shared.status()).toBe(200);

  const other = await browser.newContext({ baseURL: env("TETHER_E2E_B_URL") });
  try {
    const theirs = await other.newPage();
    await signIn(theirs);
    const home = env("TETHER_E2E_B_HOME");
    await mkdir(join(home, "projects", "billing"), { recursive: true });
    const untouched = await hashTree(home);
    const opened = await theirs.request.post("/api/packages", {
      data: await shared.body(),
      headers: { origin: new URL(theirs.url()).origin, "content-type": "application/octet-stream" },
    });
    expect(opened.status(), await opened.text()).toBe(201);
    const { manifest } = (await opened.json()) as { manifest: { package_id: string; shared_by: string } };
    expect(manifest.shared_by).toBe("Dana");
    expect(await hashTree(home), "reading a package adds nothing").toEqual(untouched);

    await theirs.goto(`/packages/${manifest.package_id}`);
    await expect(theirs.getByText("No folder chosen yet")).toBeVisible();
    await expect(theirs.getByRole("button", { name: "Preview" })).toBeDisabled();
    await theirs.getByRole("button", { name: "Choose a folder" }).click();
    const browse = theirs.getByRole("dialog", { name: "Choose a folder" });
    await browse.getByRole("button", { name: "projects", exact: true }).click();
    await browse.getByRole("button", { name: "billing", exact: true }).click();
    await expect(browse.getByText("There are no folders in here.")).toBeVisible();
    await browse.getByRole("button", { name: "Choose this folder" }).click();
    await expect(theirs.getByText(/\/projects\/billing$/)).toBeVisible();
    await theirs.getByRole("button", { name: "Preview" }).click();
    await theirs.getByRole("dialog").getByRole("button", { name: "Apply" }).click();
    await expect(theirs.getByText("Session added")).toBeVisible();

    const added = [...(await hashTree(home)).keys()].filter((path) => !untouched.has(path) && path.endsWith(".jsonl"));
    expect(added).toHaveLength(1);
    expect(added[0]).toMatch(/\.claude\/projects\/[^/]*-projects-billing\//);
    const [listed] = await sessions(theirs, { shared: "true" });
    expect(listed?.key).toBeDefined();
    await theirs.goto(`/sessions/${listed?.key ?? ""}`);
    await expect(theirs.getByText(/Shared by Dana/).first()).toBeVisible();
  } finally {
    await other.close();
  }
  expect(await hashTree(sharer)).toEqual(before);
});
