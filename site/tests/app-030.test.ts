import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { agents } from "../app/content/agents";
import { agentsAr } from "../app/content/agents-ar";

const files = readdirSync("app", { recursive: true, encoding: "utf8" }).filter((f) => /\.tsx?$/.test(f));
const where = (pattern: RegExp) =>
  files.flatMap((f) =>
    readFileSync(join("app", f), "utf8")
      .split("\n")
      .flatMap((line, i) => (pattern.test(line) ? [`${f}:${i + 1} ${line.trim().slice(0, 90)}`] : [])),
  );
const both = (path: string) => ["docs", "docs-ar"].map((lang) => readFileSync(join("app/routes", lang, path), "utf8"));
const changes = (slug: string): [string[], string[]] => [agents.find((a) => a.slug === slug)!.changes, agentsAr[slug]!.changes];

describe("the site describes Tether.ai 0.3", () => {
  it("has only the commands and settings that exist", () => {
    expect(where(/--mode\b|raw\|handoff|\| openai \|/)).toEqual([]);
    for (const cli of both("reference/cli.tsx"))
      for (const text of ["tether handoff", "HANDOFF.md", "--print", "copy|delete|sync", "disable|delete|sync", "share-history"])
        expect(cli).toContain(text);
  });

  it("promises no change to Cursor's chats, and only delete and rename for Antigravity's", () => {
    const [cursor, cursorAr] = changes("cursor");
    expect(cursor.join()).not.toMatch(/prune|fork|receive/i);
    expect(cursorAr.join()).not.toMatch(/فرِّع|استقبل/);
    for (const slug of ["antigravity", "antigravity-cli"]) {
      const [en, ar] = changes(slug);
      expect(en.join()).toMatch(/delete and rename/i);
      expect(en.join()).not.toMatch(/prune|receive/i);
      expect(ar.join()).not.toMatch(/فرِّع|استقبل/);
    }
    for (const slug of ["claude", "codex", "opencode", "cursor-cli"]) expect(changes(slug)[0].join()).toMatch(/prune, fork and edit/i);
  });

  it("explains sync groups, shared history and several sessions at once, in both languages", () => {
    for (const page of [...both("guides/skills.tsx"), ...both("guides/mcp-servers.tsx")]) expect(page).toContain('id="sync"');
    for (const page of both("guides/accounts.tsx")) expect(page).toContain("tether accounts share-history");
    for (const page of both("guides/move-sessions.tsx")) {
      expect(page).toContain('id="several"');
      expect(page).toContain("tether handoff 3f9a2c");
    }
    for (const page of both("guides/prune-and-fork.tsx")) expect(page).toContain("--cwd");
  });

  it("names the Docker mounts of the other agents", () => {
    for (const page of both("guides/docker.tsx"))
      for (const folder of [".cursor", ".grok", ".gemini", ".local/share/opencode", ".config/opencode"])
        expect(page).toContain(`{HOME}/${folder}:/host-home/${folder}`);
  });
});
