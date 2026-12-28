import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const files = readdirSync("app", { recursive: true, encoding: "utf8" }).filter((f) => /\.tsx?$/.test(f));
const where = (pattern: RegExp) =>
  files.flatMap((f) =>
    readFileSync(join("app", f), "utf8")
      .split("\n")
      .flatMap((line, i) => (pattern.test(line) ? [`${f}:${i + 1} ${line.trim().slice(0, 90)}`] : [])),
  );
const page = (path: string) => readFileSync(join("app/routes", path), "utf8");

// Tether.ai 0.2.1 does less by itself than the versions before it. The site must not promise the old help.
describe("the site describes Tether.ai 0.2.1", () => {
  it("never says that sharing finds or hides secrets by itself", () => {
    expect(where(/secrets? (hidden|masked before|stay hidden",)|with its secrets|API keys|secrets masked<|secret check|look like secrets\. All|untick|Save package|مع إخفاء (أسرارها|الأسرار، وافتح)|الأسرار تبقى مخفية|فحص الأسرار|تبدو أسرارًا (محدَّدة|\. كلها)|تُلغِ تحديد/)).toEqual([]);
  });

  it("has no setup code: the admin only chooses a username and a password", () => {
    expect(where(/setup code|one-time|setup link|رمز الإعداد|المستخدم مرة واحدة|يُستخدم مرة واحدة|بالرمز المؤقت|رابط الإعداد/)).toEqual([]);
  });

  it("offers no way to name an account", () => {
    expect(where(/accounts label|list\|label|name your profiles|name each profile|name the profiles|rename a profile|renamed profiles|\[labels\]|ask for names|how to name them|give the profile a name|سمِّ (ال)?ملف|وتسمّيها|وكيف تسمّيها|لتسمية كل|ويسأل عن الأسماء/i)).toEqual([]);
  });

  it("has only the options and commands that exist", () => {
    expect(where(/--keep-secrets|--name\b|tether import [\w-]+\.tether|tether import <file>/)).toEqual([]);
    for (const cli of ["docs/reference/cli.tsx", "docs-ar/reference/cli.tsx"])
      for (const option of ["--by", "--note", "--hide", "--hide-from", "--cwd", "tether open <file>"]) expect(page(cli)).toContain(option);
  });

  it("does not say that Docker mounts the agent folders read-only", () => {
    expect(where(/agent folders read-only|\.claude:\/host-home\/\.claude:ro|مجلدات وكلائك للقراءة فقط/)).toEqual([]);
    for (const docker of ["docs/guides/docker.tsx", "docs-ar/guides/docker.tsx"]) expect(page(docker)).toContain("{HOME}:/host-home:ro");
  });

  it("says what to do about a damaged index, in both languages", () => {
    for (const faq of ["docs/reference/faq.tsx", "docs-ar/reference/faq.tsx"]) {
      expect(page(faq)).toContain('id="damaged"');
      expect(page(faq)).toContain("Rebuild the index");
      expect(page(faq)).toContain("tether index rebuild");
    }
  });
});
