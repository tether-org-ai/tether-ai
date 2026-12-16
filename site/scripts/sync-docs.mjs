// Copy the repository's Markdown docs into the Starlight site (docs/engineering-handbook.md, section 11.1).
//
// docs/**/*.md (except docs/superpowers/ and docs/design/) and the root CONTRIBUTING.md, SECURITY.md and
// CHANGELOG.md become pages under site/src/content/docs/. Each page gets its title from its first "# " heading.
// Links to other synced files become site paths under the base (absolute, so the links validator checks them),
// links to any other file of the repository become GitHub URLs,
// and a link to a file that does not exist stops the build. Images a page shows are copied next to it.
//
// Run as a script (`pnpm --dir site sync`, also part of `build` and `dev`), or import syncDocs and rewriteLink.
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { dirname, join, posix, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const SKIPPED_FOLDERS = new Set(["superpowers", "design"]);
const ROOT_PAGES = ["CONTRIBUTING.md", "SECURITY.md", "CHANGELOG.md"];
const ALERTS = { NOTE: "note", TIP: "tip", IMPORTANT: "caution", WARNING: "caution", CAUTION: "danger" };
const IMAGES = "_images";

/** The page slug of a synced file, as Starlight derives it from the generated file: docs/SDD.md → "sdd". */
function slugOf(repoPath) {
  const inside = repoPath.startsWith("docs/") ? repoPath.slice("docs/".length) : repoPath;
  return inside
    .replace(/\.md$/, "")
    .split("/")
    .map((part) => part.toLowerCase().replace(/[^a-z0-9._-]+/g, "-"))
    .join("/");
}

/** Every Markdown file under `folder`, as repository paths, skipping the folders that are not docs. */
function markdownUnder(folder, repoRoot) {
  const found = [];
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    const full = join(folder, entry.name);
    if (entry.isDirectory()) {
      if (!(dirname(full) === join(repoRoot, "docs") && SKIPPED_FOLDERS.has(entry.name))) {
        found.push(...markdownUnder(full, repoRoot));
      }
    } else if (entry.isFile() && entry.name.endsWith(".md")) {
      found.push(relative(repoRoot, full).split(sep).join("/"));
    }
  }
  return found;
}

/**
 * Rewrite one link of the synced file `fromFile` (a repository path such as "docs/SDD.md").
 * `known` is { slugs: Map<repository path, slug>, repoRoot, repoUrl, base } (base: the site's path, "/tether-ai").
 * Throws when the link points at a file that does not exist.
 */
export function rewriteLink(href, fromFile, known) {
  if (/^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith("//") || href.startsWith("#") || href === "") {
    return href;
  }
  const cut = href.search(/[?#]/);
  const path = cut === -1 ? href : href.slice(0, cut);
  const suffix = cut === -1 ? "" : href.slice(cut);
  if (path === "") return href;
  let decoded;
  try {
    decoded = decodeURIComponent(path);
  } catch {
    decoded = path;
  }
  const target = posix.normalize(
    decoded.startsWith("/") ? decoded.slice(1) : posix.join(posix.dirname(fromFile), decoded),
  );
  if (target.startsWith("../")) {
    throw new Error(`${fromFile}: the link ${href} points outside the repository`);
  }
  const clean = target.replace(/\/$/, "");
  const slug = known.slugs.get(clean);
  if (slug !== undefined) {
    const from = known.slugs.get(fromFile) ?? slugOf(fromFile);
    if (slug === from && suffix.startsWith("#")) return suffix;
    return `${known.base.replace(/\/$/, "")}/${slug}/${suffix}`;
  }
  const onDisk = join(known.repoRoot, clean);
  if (!existsSync(onDisk)) {
    throw new Error(`${fromFile}: the link ${href} points at ${clean}, which does not exist`);
  }
  const kind = statSync(onDisk).isDirectory() ? "tree" : "blob";
  return `${known.repoUrl}/${kind}/main/${clean}${suffix}`;
}

const LINK = /(!?)\[((?:[^\][]|\[[^\]]*\])*)\]\(\s*(<[^>]+>|[^)\s]+)(\s+"[^"]*")?\s*\)/g;

/** `text.replace(pattern, fn)`, except for matches that start inside an inline code span. */
function replaceOutsideCode(text, pattern, fn) {
  const code = [...text.matchAll(/(`+)[^`]*?\1/g)].map((m) => [m.index, m.index + m[0].length]);
  return text.replace(pattern, (...args) => {
    const offset = args.at(-2);
    return code.some(([from, to]) => offset >= from && offset < to) ? args[0] : fn(...args);
  });
}

/** Rewrite each Markdown and HTML link of a line with `change(bang, href)` ("!" for an image), outside code. */
function rewriteLinks(line, change) {
  const markdown = replaceOutsideCode(line, LINK, (_, bang, label, raw, titlePart = "") => {
    const href = raw.startsWith("<") ? raw.slice(1, -1) : raw;
    return `${bang}[${label}](${change(bang, href)}${titlePart})`;
  });
  return replaceOutsideCode(
    markdown,
    /(<(a|img)\s[^>]*?\b(?:href|src)=")([^"]+)(")/g,
    (_, start, tag, href, end) => `${start}${change(tag === "img" ? "!" : "", href)}${end}`,
  );
}

/** Turn GitHub alerts (`> [!TIP]` and the quoted lines after it) into Starlight asides (`:::tip`). */
function alertsToAsides(lines) {
  const out = [];
  for (let i = 0; i < lines.length; i++) {
    const head = /^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$/.exec(lines[i]);
    if (!head) {
      out.push(lines[i]);
      continue;
    }
    out.push(`:::${ALERTS[head[1]]}`);
    while (i + 1 < lines.length && /^>/.test(lines[i + 1])) {
      i += 1;
      out.push(lines[i].replace(/^>\s?/, ""));
    }
    out.push(":::");
  }
  return out;
}

/** The page text for one synced file: front matter with its title and edit link, then the rewritten body. */
function pageFor(repoPath, text, known, copyImage) {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  let title = posix.basename(repoPath, ".md");
  let inFence = false;
  let fence = "";
  let titleTaken = false;
  const body = [];
  for (const line of lines) {
    const opener = /^\s*(`{3,}|~{3,})/.exec(line);
    if (opener && (!inFence || opener[1].startsWith(fence))) {
      inFence = !inFence;
      fence = inFence ? opener[1] : "";
      body.push(line);
      continue;
    }
    if (inFence) {
      body.push(line);
      continue;
    }
    const heading = /^#\s+(.+?)\s*#*\s*$/.exec(line);
    if (heading && !titleTaken) {
      title = heading[1];
      titleTaken = true;
      continue;
    }
    const definition = /^(\s{0,3}\[[^\]]+\]:\s*)(\S+)(.*)$/.exec(line);
    if (definition) {
      body.push(definition[1] + rewriteLink(definition[2], repoPath, known) + definition[3]);
      continue;
    }
    body.push(rewriteLinks(line, (bang, href) => (bang ? copyImage(href) : rewriteLink(href, repoPath, known))));
  }
  while (body.length && body[0].trim() === "") body.shift();
  const front = [
    "---",
    `title: ${JSON.stringify(title)}`,
    `editUrl: ${JSON.stringify(`${known.repoUrl}/edit/main/${repoPath}`)}`,
    "---",
    "",
  ];
  return front.concat(alertsToAsides(body)).join("\n");
}

/**
 * Write every synced page into `outDir` (emptied first). `docsRoot` is the repository's docs/ folder; the root
 * pages are read from its parent. Returns the slugs written, sorted.
 */
export function syncDocs({ docsRoot, outDir, repoUrl, base = "/tether-ai" }) {
  const repoRoot = dirname(resolve(docsRoot));
  const sources = markdownUnder(resolve(docsRoot), repoRoot).concat(
    ROOT_PAGES.filter((name) => existsSync(join(repoRoot, name))),
  );
  const slugs = new Map(sources.map((path) => [path, slugOf(path)]));
  const known = { slugs, repoRoot, repoUrl, base };
  rmSync(outDir, { recursive: true, force: true });
  for (const repoPath of sources) {
    const slug = slugs.get(repoPath);
    const pageFile = join(outDir, `${slug}.md`);
    mkdirSync(dirname(pageFile), { recursive: true });
    const copyImage = (href) => {
      if (/^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith("//")) return href;
      const source = posix.normalize(posix.join(posix.dirname(repoPath), decodeURIComponent(href.split(/[?#]/)[0])));
      if (source.startsWith("../") || !existsSync(join(repoRoot, source))) {
        throw new Error(`${repoPath}: the image ${href} points at ${source}, which does not exist`);
      }
      const name = source.replace(/\//g, "__");
      mkdirSync(join(dirname(pageFile), IMAGES), { recursive: true });
      copyFileSync(join(repoRoot, source), join(dirname(pageFile), IMAGES, name));
      return `./${IMAGES}/${name}`;
    };
    writeFileSync(pageFile, pageFor(repoPath, readFileSync(join(repoRoot, repoPath), "utf8"), known, copyImage));
  }
  return { pages: [...slugs.values()].sort() };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const site = resolve(dirname(fileURLToPath(import.meta.url)), "..");
  try {
    const { pages } = syncDocs({
      docsRoot: join(site, "..", "docs"),
      outDir: join(site, "src", "content", "docs"),
      repoUrl: "https://github.com/tether-org-ai/tether-ai",
    });
    console.log(`sync-docs: ${pages.length} pages`);
  } catch (error) {
    console.error(`sync-docs: ${error.message}`);
    process.exit(1);
  }
}
