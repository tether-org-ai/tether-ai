import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { describe, expect, it } from "vitest";
import { checkDist } from "../scripts/check-dist.mjs";

const page = (body = "", head = "") =>
  `<!doctype html><html lang="en"><head><title>T</title><meta name="description" content="d"><link rel="icon" href="/tether-ai/favicon.svg">${head}</head><body><h1>H</h1>${body}</body></html>`;

const sitemap = (...paths: string[]) =>
  `<urlset>${paths.map((p) => `<url><loc>https://tether-org-ai.github.io/tether-ai${p}</loc></url>`).join("")}</urlset>`;

/** A clean two-page site, with `files` laid over it (null removes a file). */
function site(files: Record<string, string | null> = {}) {
  const dir = mkdtempSync(join(tmpdir(), "tether-dist-"));
  const all: Record<string, string | null> = {
    "index.html": page('<a href="/tether-ai/docs/#top">d</a>'),
    "docs/index.html": page(),
    "404.html": page(),
    "sitemap.xml": sitemap("/", "/docs/"),
    "assets/a.css": "",
    "favicon.svg": "",
    "pagefind/pagefind.js": "",
    ...files,
  };
  for (const [file, text] of Object.entries(all)) {
    if (text === null) continue;
    mkdirSync(dirname(join(dir, file)), { recursive: true });
    writeFileSync(join(dir, file), text);
  }
  return dir;
}

async function problems(files: Record<string, string | null>) {
  const found = await checkDist(site(files), { basePath: "/tether-ai/" });
  return found.map((p) => `${p.file}: ${p.message}`).join("\n");
}

describe("checkDist", () => {
  it("passes a clean site", async () => {
    const html = page(
      '<a href="#x">h</a><a href="https://github.com/x">g</a><a href="/tether-ai/">home</a><a href="/tether-ai/assets/a.css">f</a>',
      '<link rel="stylesheet" href="/tether-ai/assets/a.css"><link rel="canonical" href="https://tether-org-ai.github.io/tether-ai/">',
    );
    expect(await problems({ "index.html": html })).toBe("");
  });

  it("flags a page that links no icon: a site in a subfolder gets none by itself", async () => {
    const bare = page().replace(/<link rel="icon"[^>]*>/, "");
    expect(await problems({ "docs/index.html": bare })).toBe("docs/index.html: no icon");
  });

  it("flags an icon whose file is missing", async () => {
    expect(await problems({ "favicon.svg": null })).toContain("no file at /tether-ai/favicon.svg");
  });

  it("flags a broken internal link", async () => {
    expect(await problems({ "index.html": page('<a href="/tether-ai/docs/nope/">x</a>') })).toContain(
      "no page at /tether-ai/docs/nope/",
    );
  });

  it("flags a link that leaves the base path", async () => {
    expect(await problems({ "index.html": page('<a href="/docs/">x</a>') })).toContain("outside /tether-ai/");
  });

  it("flags an internal link without the trailing slash", async () => {
    expect(await problems({ "index.html": page('<a href="/tether-ai/docs">x</a>') })).toContain("add a trailing slash");
  });

  it("flags a relative link, which would break below another page", async () => {
    expect(await problems({ "index.html": page('<a href="docs/">x</a>') })).toContain("relative link");
  });

  it.each([
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=X">',
    '<script src="https://cdn.example.com/a.js"></script>',
    '<img src="//cdn.example.com/a.png" alt="">',
  ])("flags a resource from another origin: %s", async (tag) => {
    expect(await problems({ "index.html": page(tag) })).toContain("loads from another origin");
  });

  it("flags a stylesheet that loads from another origin", async () => {
    expect(await problems({ "assets/a.css": "@font-face{src:url(https://fonts.gstatic.com/a.woff2)}" })).toContain(
      "loads from another origin",
    );
  });

  it("flags a missing asset", async () => {
    expect(await problems({ "index.html": page('<img src="/tether-ai/assets/no.png" alt="">') })).toContain(
      "no file at /tether-ai/assets/no.png",
    );
  });

  it.each([
    ['<html lang="en"><head><meta name="description" content="d"></head><body><h1>H</h1></body></html>', "no <title>"],
    ['<html lang="en"><head><title>T</title></head><body><h1>H</h1></body></html>', "no meta description"],
    ['<html><head><title>T</title><meta name="description" content="d"></head><body><h1>H</h1></body></html>', "no lang"],
    ['<html lang="en"><head><title>T</title><meta name="description" content="d"></head><body></body></html>', "0 <h1>"],
    [page("<h1>again</h1>"), "2 <h1>"],
  ])("flags missing metadata: %s", async (html, message) => {
    expect(await problems({ "index.html": html })).toContain(message);
  });

  it("flags missing site files", async () => {
    expect(await problems({ "404.html": null })).toContain("404.html is missing");
    expect(await problems({ "sitemap.xml": null })).toContain("sitemap.xml is missing");
    expect(await problems({ "sitemap.xml": sitemap("/") })).toContain("not in sitemap.xml");
    expect(await problems({ "pagefind/pagefind.js": null })).toContain("pagefind/pagefind.js is missing");
  });
});
