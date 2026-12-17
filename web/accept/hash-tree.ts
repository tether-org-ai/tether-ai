import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { lstat, readdir, readlink } from "node:fs/promises";
import { join } from "node:path";

/**
 * Every entry under `root` (dotfiles and hidden folders included) as relative path to digest: a file's digest is its
 * mode and content, a folder's its mode, a symlink's its target string. Links are never followed, so a link's target
 * outside the tree cannot hide or add a change.
 */
export async function hashTree(root: string): Promise<Map<string, string>> {
  const found = new Map<string, string>();
  async function walk(folder: string, prefix: string): Promise<void> {
    for (const name of await readdir(folder)) {
      const path = join(folder, name);
      const key = prefix + name;
      const stats = await lstat(path);
      const mode = (stats.mode & 0o7777).toString(8);
      if (stats.isSymbolicLink()) {
        found.set(key, `link ${await readlink(path)}`);
      } else if (stats.isDirectory()) {
        found.set(key, `dir ${mode}`);
        await walk(path, `${key}/`);
      } else {
        found.set(key, `file ${mode} ${await digest(path)}`);
      }
    }
  }
  await walk(root, "");
  return found;
}

async function digest(path: string): Promise<string> {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(path)) hash.update(chunk as Buffer);
  return hash.digest("hex");
}
