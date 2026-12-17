import { chmodSync, mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { hashTree } from "./hash-tree";

/** The hash walker AC-5 rests on: a change anywhere under a folder must show. */
let root: string;

test.beforeEach(() => {
  root = mkdtempSync(join(tmpdir(), "hash-tree-"));
  mkdirSync(join(root, ".hidden", "deep"), { recursive: true });
  writeFileSync(join(root, ".hidden", "deep", ".env"), "a=1\n");
  writeFileSync(join(root, "plain.txt"), "plain\n");
  writeFileSync(join(root, "other.txt"), "other\n");
  symlinkSync("plain.txt", join(root, "link"));
});

test.afterEach(() => {
  rmSync(root, { recursive: true, force: true });
});

test("an untouched tree gives the same map twice", async () => {
  expect(await hashTree(root)).toEqual(await hashTree(root));
  expect([...(await hashTree(root)).keys()].sort()).toEqual([
    ".hidden",
    ".hidden/deep",
    ".hidden/deep/.env",
    "link",
    "other.txt",
    "plain.txt",
  ]);
});

test("a change in a hidden file is seen", async () => {
  const before = await hashTree(root);
  writeFileSync(join(root, ".hidden", "deep", ".env"), "a=2\n");
  expect((await hashTree(root)).get(".hidden/deep/.env")).not.toBe(before.get(".hidden/deep/.env"));
});

test("a changed symlink target is seen, and a link is never followed", async () => {
  const before = await hashTree(root);
  rmSync(join(root, "link"));
  symlinkSync("other.txt", join(root, "link"));
  expect((await hashTree(root)).get("link")).not.toBe(before.get("link"));
  // A link to a folder is one entry: its target's files are not listed again under it.
  symlinkSync(".hidden", join(root, "dirlink"));
  expect([...(await hashTree(root)).keys()].filter((key) => key.startsWith("dirlink"))).toEqual(["dirlink"]);
});

test("a changed file mode is seen", async () => {
  const before = await hashTree(root);
  chmodSync(join(root, "plain.txt"), 0o755);
  expect((await hashTree(root)).get("plain.txt")).not.toBe(before.get("plain.txt"));
});

test("a new empty folder is seen", async () => {
  const before = await hashTree(root);
  mkdirSync(join(root, ".new"));
  expect((await hashTree(root)).size).toBe(before.size + 1);
});
