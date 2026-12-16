// Tests for sync-docs.mjs: run with `pnpm --dir site test` (node --test).
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative } from "node:path";
import { test } from "node:test";

import { rewriteLink, syncDocs } from "./sync-docs.mjs";

const REPO_URL = "https://github.com/acme/tool";

/** A throwaway repository: { "docs/SDD.md": "...", ... } written under a temp folder. */
function repo(files) {
  const root = mkdtempSync(join(tmpdir(), "sync-docs-"));
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), text);
  }
  return root;
}

function sync(root) {
  const outDir = join(root, "site/src/content/docs");
  const result = syncDocs({ docsRoot: join(root, "docs"), outDir, repoUrl: REPO_URL, base: "/docs-base" });
  const read = (path) => readFileSync(join(outDir, path), "utf8");
  return { outDir, result, read };
}

function listed(folder) {
  return readdirSync(folder, { recursive: true, withFileTypes: true })
    .filter((e) => e.isFile())
    .map((e) => relative(folder, join(e.parentPath, e.name)))
    .sort();
}

test("title comes from the first H1", () => {
  const root = repo({ "docs/SDD.md": "Intro line\n\n# Software design\n\nBody\n\n# Second\n" });
  const { read } = sync(root);
  const page = read("sdd.md");
  assert.match(page, /^---\ntitle: "Software design"\n/);
  assert.doesNotMatch(page, /^# Software design$/m, "the H1 becomes the title, not a second heading");
  assert.match(page, /^# Second$/m);
});

test("a link to another synced doc becomes a site path under the base", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n\nSee [the SRS](./SRS.md) and [formats](formats/README.md).\n",
    "docs/SRS.md": "# SRS\n",
    "docs/formats/README.md": "# Formats\n\nBack to [the SDD](../SDD.md).\n",
  });
  const { read } = sync(root);
  assert.match(read("sdd.md"), /\[the SRS\]\(\/docs-base\/srs\/\)/);
  assert.match(read("sdd.md"), /\[formats\]\(\/docs-base\/formats\/readme\/\)/);
  assert.match(read("formats/readme.md"), /\[the SDD\]\(\/docs-base\/sdd\/\)/);
});

test("a link outside docs becomes a GitHub URL", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n\n[code](../src/app.py), [folder](../src/) and [plan](superpowers/plan.md).\n",
    "src/app.py": "x = 1\n",
    "docs/superpowers/plan.md": "# Plan\n",
  });
  const page = sync(root).read("sdd.md");
  assert.match(page, /\[code\]\(https:\/\/github\.com\/acme\/tool\/blob\/main\/src\/app\.py\)/);
  assert.match(page, /\[folder\]\(https:\/\/github\.com\/acme\/tool\/tree\/main\/src\)/);
  assert.match(page, /\[plan\]\(https:\/\/github\.com\/acme\/tool\/blob\/main\/docs\/superpowers\/plan\.md\)/);
});

test("the repository's own docs outside docs/ are synced and linked as pages", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n\nRead [how to help](../CONTRIBUTING.md).\n",
    "CONTRIBUTING.md": "# Contributing\n\nSee [the SDD](docs/SDD.md#goals).\n",
  });
  const { read } = sync(root);
  assert.match(read("sdd.md"), /\[how to help\]\(\/docs-base\/contributing\/\)/);
  assert.match(read("contributing.md"), /\[the SDD\]\(\/docs-base\/sdd\/#goals\)/);
});

test("a fragment is kept", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n\n[a](./SRS.md#13-acceptance) and [b](#local-part).\n",
    "docs/SRS.md": "# SRS\n",
  });
  const page = sync(root).read("sdd.md");
  assert.match(page, /\[a\]\(\/docs-base\/srs\/#13-acceptance\)/);
  assert.match(page, /\[b\]\(#local-part\)/);
});

test("an absolute URL is untouched", () => {
  for (const href of ["https://example.com/a.md", "mailto:x@example.com", "http://127.0.0.1:8765/"]) {
    assert.equal(
      rewriteLink(href, "docs/SDD.md", { slugs: new Map(), repoRoot: "/nowhere", repoUrl: REPO_URL, base: "/b" }),
      href,
    );
  }
});

test("a link to a missing file throws and names it", () => {
  const root = repo({ "docs/SDD.md": "# SDD\n\nSee [gone](./GONE.md).\n" });
  assert.throws(
    () => sync(root),
    (error) => {
      assert.match(error.message, /docs\/SDD\.md/);
      assert.match(error.message, /\.\/GONE\.md/);
      return true;
    },
  );
});

test("links inside code are left alone", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n\n```md\n[x](./GONE.md)\n```\n\nInline `[y](./GONE.md)` too.\n",
  });
  const page = sync(root).read("sdd.md");
  assert.match(page, /\[x\]\(\.\/GONE\.md\)/);
  assert.match(page, /`\[y\]\(\.\/GONE\.md\)`/);
});

test("an image a page shows is copied next to it", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n\n![logo](design/brand/logo.svg)\n",
    "docs/design/brand/logo.svg": "<svg/>",
  });
  const { outDir, read } = sync(root);
  const target = /!\[logo\]\(\.\/(_images\/[^)]+)\)/.exec(read("sdd.md"));
  assert.ok(target, read("sdd.md"));
  assert.equal(readFileSync(join(outDir, target[1]), "utf8"), "<svg/>");
});

test("docs/superpowers and docs/design are not copied", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n",
    "docs/superpowers/plans/p.md": "# Plan\n",
    "docs/design/notes.md": "# Design\n",
  });
  const { outDir, result } = sync(root);
  assert.deepEqual(listed(outDir), ["sdd.md"]);
  assert.deepEqual(result.pages, ["sdd"]);
});

test("running twice gives the same files", () => {
  const root = repo({ "docs/SDD.md": "# SDD\n\n[srs](SRS.md)\n", "docs/SRS.md": "# SRS\n" });
  const first = sync(root);
  const before = listed(first.outDir).map((p) => [p, first.read(p)]);
  writeFileSync(join(first.outDir, "stale.md"), "# Left over\n");
  const second = sync(root);
  assert.deepEqual(
    listed(second.outDir).map((p) => [p, second.read(p)]),
    before,
  );
});

test("a GitHub alert becomes a Starlight aside", () => {
  const root = repo({ "docs/SDD.md": "# SDD\n\n> [!TIP]\n> **Lesson.** Read this.\n> Second line.\n\nAfter.\n" });
  const page = sync(root).read("sdd.md");
  assert.match(page, /:::tip\n\*\*Lesson\.\*\* Read this\.\nSecond line\.\n:::\n\nAfter\./);
});

test("a link whose text is code is rewritten", () => {
  const root = repo({
    "docs/SDD.md": "# SDD\n\nSee [`SRS.md`](SRS.md) and `[not](./GONE.md)`.\n",
    "docs/SRS.md": "# SRS\n",
  });
  const page = sync(root).read("sdd.md");
  assert.match(page, /\[`SRS\.md`\]\(\/docs-base\/srs\/\)/);
  assert.match(page, /`\[not\]\(\.\/GONE\.md\)`/);
});

test("HTML links and images are rewritten like Markdown ones", () => {
  const root = repo({
    "docs/SDD.md": '# SDD\n\n<sub>See the <a href="SRS.md">SRS</a>.</sub> <img src="design/x.svg" width="20" alt="">\n',
    "docs/SRS.md": "# SRS\n",
    "docs/design/x.svg": "<svg/>",
  });
  const page = sync(root).read("sdd.md");
  assert.match(page, /<a href="\/docs-base\/srs\/">SRS<\/a>/);
  assert.match(page, /<img src="\.\/_images\/docs__design__x\.svg" width="20" alt="">/);
});
