// The last gate before publishing: every internal link lands, nothing loads from another site, every page has its
// metadata. Prints each problem and exits 1.
import { existsSync } from "node:fs";
import { readdir, readFile } from "node:fs/promises";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { parse } from "node-html-parser";

const REMOTE = /^(https?:)?\/\//i;
const RESOURCE_RELS = ["stylesheet", "preload", "modulepreload", "icon", "apple-touch-icon", "manifest", "prefetch", "preconnect", "dns-prefetch"];

export async function checkDist(dir, { basePath }) {
  const problems = [];
  const report = (file, message) => problems.push({ file, message });
  const files = (await readdir(dir, { recursive: true, withFileTypes: true }))
    .filter((entry) => entry.isFile())
    .map((entry) => relative(dir, join(entry.parentPath, entry.name)).split(sep).join("/"));

  /** What is wrong with a same-site address, or null. */
  function broken(url) {
    if (!url.startsWith(basePath)) return `${url} is outside ${basePath}`;
    const path = url.slice(basePath.length);
    const name = path.split("/").pop();
    if (name && !name.includes(".")) return `${url}: add a trailing slash`;
    const file = name ? path : `${path}index.html`;
    return existsSync(join(dir, decodeURI(file))) ? null : `no ${name ? "file" : "page"} at ${url}`;
  }

  function checkResource(file, url) {
    if (!url || url.startsWith("data:")) return;
    if (REMOTE.test(url)) return report(file, `loads from another origin: ${url}`);
    const bad = broken(url.split(/[?#]/)[0]);
    if (bad) report(file, bad);
  }

  for (const file of files) {
    if (file.endsWith(".css")) {
      const css = await readFile(join(dir, file), "utf8");
      for (const [, url] of css.matchAll(/(?:url\(|@import\s+)\s*["']?((?:https?:)?\/\/[^"')\s;]+)/gi)) {
        report(file, `loads from another origin: ${url}`);
      }
    }
    if (!file.endsWith(".html") || file.startsWith("pagefind/")) continue;
    const html = parse(await readFile(join(dir, file), "utf8"));

    if (!html.querySelector("html")?.getAttribute("lang")) report(file, "no lang on <html>");
    if (!html.querySelector("title")?.text.trim()) report(file, "no <title>");
    if (!html.querySelector('meta[name="description"]')?.getAttribute("content")) report(file, "no meta description");
    // A browser looks for /favicon.ico at the root of the domain, which is not this site.
    if (!html.querySelector('link[rel~="icon"]')) report(file, "no icon");
    const headings = html.querySelectorAll("h1").length;
    if (headings !== 1) report(file, `${headings} <h1>, expected 1`);

    for (const a of html.querySelectorAll("a[href]")) {
      const href = a.getAttribute("href");
      if (href.startsWith("#") || REMOTE.test(href) || /^(mailto|tel):/i.test(href)) continue;
      if (!href.startsWith("/")) {
        report(file, `relative link: ${href}`);
        continue;
      }
      const bad = broken(href.split(/[?#]/)[0]);
      if (bad) report(file, bad);
    }
    for (const link of html.querySelectorAll("link[href]")) {
      const rel = (link.getAttribute("rel") ?? "").split(/\s+/);
      if (rel.some((r) => RESOURCE_RELS.includes(r))) checkResource(file, link.getAttribute("href"));
    }
    for (const el of html.querySelectorAll("script[src], img, source, iframe, video, audio, embed")) {
      checkResource(file, el.getAttribute("src"));
      for (const candidate of (el.getAttribute("srcset") ?? "").split(",")) checkResource(file, candidate.trim().split(/\s+/)[0]);
    }
  }

  if (!files.includes("404.html")) report("404.html", "404.html is missing");
  if (!files.includes("pagefind/pagefind.js")) report("pagefind/pagefind.js", "pagefind/pagefind.js is missing");
  if (!files.includes("sitemap.xml")) {
    report("sitemap.xml", "sitemap.xml is missing");
  } else {
    const sitemap = await readFile(join(dir, "sitemap.xml"), "utf8");
    for (const file of files.filter((f) => f === "index.html" || f.endsWith("/index.html"))) {
      if (file.startsWith("pagefind/")) continue;
      const path = `${basePath}${file.slice(0, -"index.html".length)}`;
      if (!sitemap.includes(`${path}</loc>`)) report(file, `${path} is not in sitemap.xml`);
    }
  }
  return problems;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const dir = process.argv[2] ?? "dist";
  const problems = await checkDist(dir, { basePath: "/tether-ai/" });
  for (const { file, message } of problems) console.error(`${file}: ${message}`);
  console.log(problems.length ? `${problems.length} problem(s)` : `${dir}/ is ready`);
  process.exitCode = problems.length ? 1 : 0;
}
