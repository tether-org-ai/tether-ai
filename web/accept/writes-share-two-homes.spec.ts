import { expect, test } from "@playwright/test";

import { EXPORT_SESSIONS } from "./fixture-facts";
import { hashTree } from "./hash-tree";
import { change, env, profileOf, sessionKeyOf, sessions, signIn } from "./helpers";

/**
 * AC-13 (SRS section 13): share a Claude Code session from one person's server and add it on another's, in the folder
 * they have the project in. It is listed there as shared, and nothing changes at the sharer's. Finding the clone of the
 * same repository is tested in `tests/api/test_import.py`; resuming needs Claude Code and is on the manual list.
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
    const untouched = await hashTree(home);
    const opened = await theirs.request.post("/api/packages", {
      data: await shared.body(),
      headers: { origin: new URL(theirs.url()).origin, "content-type": "application/octet-stream" },
    });
    expect(opened.status(), await opened.text()).toBe(201);
    const { manifest } = (await opened.json()) as { manifest: { package_id: string; shared_by: string } };
    expect(manifest.shared_by).toBe("Dana");
    expect(await hashTree(home), "reading a package adds nothing").toEqual(untouched);

    const target = await profileOf(theirs, "claude");
    await change(theirs, "import", { package: manifest.package_id, target, cwd: "/work/billing", title: "From Dana" });

    const added = [...(await hashTree(home)).keys()].filter((path) => !untouched.has(path) && path.endsWith(".jsonl"));
    expect(added).toHaveLength(1);
    expect(added[0]).toContain(".claude/projects/-work-billing/");
    const [listed] = await sessions(theirs, { shared: "true" });
    expect(listed?.title).toBe("From Dana");
    await theirs.goto(`/sessions/${listed?.key ?? ""}`);
    await expect(theirs.getByText(/Shared by Dana/).first()).toBeVisible();
  } finally {
    await other.close();
  }
  expect(await hashTree(sharer)).toEqual(before);
});
