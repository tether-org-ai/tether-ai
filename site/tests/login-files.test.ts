// The site makes no statement about login files, in either language: what the app does with them is not described here.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";

const APP = resolve(import.meta.dirname, "../app");
const files = (dir: string): string[] =>
  readdirSync(dir).flatMap((f) => (statSync(join(dir, f)).isDirectory() ? files(join(dir, f)) : /\.tsx?$/.test(f) ? [join(dir, f)] : []));

describe("the site's text", () => {
  it("claims nothing about login files or files that are never opened", () => {
    const claims = /auth\.json|\.credentials\.json|login files|never opens?\b|never opened|neverOpens|credentials stay|never a credential|ملفات تسجيل الدخول|لا يفتحه|لا يفتحها|لا يُفتح أبدًا|بيانات الدخول تبقى/i;
    const found = files(APP).flatMap((f) =>
      readFileSync(f, "utf8").split("\n").flatMap((line, i) => (claims.test(line) ? [`${f.slice(APP.length + 1)}:${i + 1}`] : [])),
    );
    expect(found).toEqual([]);
  });
});
