import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { pageMeta } from "../app/meta";
import { docsNav, href, page, pages, prevNext } from "../app/site-map";

const unique = (values: string[]) => new Set(values).size === values.length;
const docs = pages.filter((p) => p.section !== "site");

describe("route registry", () => {
  it("has unique ids and paths that start and end with a slash", () => {
    expect(unique(pages.map((p) => p.id))).toBe(true);
    expect(unique(pages.map((p) => p.path))).toBe(true);
    for (const p of pages) expect(p.path).toMatch(/^\/(.*\/)?$/);
  });

  it("points at files that exist, with a description of 50 to 160 characters", () => {
    for (const p of pages) {
      expect(existsSync(resolve(import.meta.dirname, "../app", p.file)), p.file).toBe(true);
      expect(p.description.length, `${p.id}: ${p.description}`).toBeGreaterThanOrEqual(50);
      expect(p.description.length, `${p.id}: ${p.description}`).toBeLessThanOrEqual(160);
    }
  });

  it("lists every docs page in the navigation exactly once", () => {
    const listed = docsNav().flatMap((group) => group.pages.map((p) => p.id));
    expect(listed.slice().sort()).toEqual(docs.map((p) => p.id).sort());
  });

  it("orders previous and next by the navigation", () => {
    const listed = docsNav().flatMap((group) => group.pages);
    expect(prevNext(listed[0]!.id).prev).toBeUndefined();
    expect(prevNext(listed.at(-1)!.id).next).toBeUndefined();
    listed.slice(1).forEach((p, i) => expect(prevNext(p.id).prev?.id).toBe(listed[i]!.id));
  });

  it("builds links with a trailing slash, and refuses unknown ids", () => {
    expect(href("docs")).toBe("/docs/");
    expect(href("docs", "start")).toBe("/docs/#start");
    expect(() => page("nope")).toThrow(/nope/);
  });

  it("gives each page its title and canonical address", () => {
    const home = pageMeta("home");
    expect(home).toContainEqual({ title: "Tether.ai" });
    expect(home).toContainEqual({ tagName: "link", rel: "canonical", href: "https://tether-org-ai.github.io/tether-ai/" });
    expect(pageMeta("docs")).toContainEqual({ title: `${page("docs").title} | Tether.ai` });
    expect(pageMeta("docs")).toContainEqual({
      property: "og:url",
      content: "https://tether-org-ai.github.io/tether-ai/docs/",
    });
  });
});
