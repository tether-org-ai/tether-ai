// Unpacks docs/design/ui-design.html into web/.design/, one HTML file per board, so a browser can render each board
// on its own at its own size. The design file is a bundle: a JSON manifest of gzip + base64 assets, a template, and a
// page order; each page is itself a bundle (its own template plus the design runtime's scripts).
//
//   node scripts/design-boards.mjs        (or: pnpm design:boards)
//
// Output: .design/<nn>-<slug>.html, .design/assets/<hash>.js, .design/fonts/*.woff2, .design/fonts.css and
// .design/boards.json (file, title, width and height of every board). The Google Fonts link in the boards is swapped
// for the bundled @fontsource files, so the boards render the same offline as the app does (NFR-PRIV-01).

import { createHash } from "node:crypto";
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = resolve(root, "../docs/design/ui-design.html");
const out = join(root, ".design");

/** The JSON inside `<script type="__bundler/<name>">`, or null when the page has none. */
function block(html, name) {
  const match = new RegExp(`<script type="__bundler/${name}">([\\s\\S]*?)</script>`).exec(html);
  return match ? JSON.parse(match[1]) : null;
}

function decode(entry) {
  const bytes = Buffer.from(entry.data, "base64");
  return entry.compressed ? gunzipSync(bytes) : bytes;
}

const slug = (title) =>
  title
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

/** Copies the Plex files the design uses and writes the @font-face rules for them. */
function fonts() {
  const families = [
    ["IBM Plex Sans", "ibm-plex-sans", [400, 500, 600]],
    ["IBM Plex Sans Condensed", "ibm-plex-sans-condensed", [500, 600]],
    ["IBM Plex Mono", "ibm-plex-mono", [400, 500]],
  ];
  mkdirSync(join(out, "fonts"), { recursive: true });
  let css = "";
  for (const [family, pkg, weights] of families) {
    for (const weight of weights) {
      const file = `${pkg}-latin-${weight}-normal.woff2`;
      copyFileSync(join(root, "node_modules/@fontsource", pkg, "files", file), join(out, "fonts", file));
      css += `@font-face{font-family:'${family}';font-weight:${weight};font-style:normal;font-display:block;src:url(fonts/${file}) format('woff2')}\n`;
    }
  }
  writeFileSync(join(out, "fonts.css"), css);
}

const outer = readFileSync(source, "utf8");
const manifest = block(outer, "manifest");
const order = block(outer, "page_order");
const template = block(outer, "template");

// Titles and sizes come from the outer template: <iframe src="about:blank#<uuid>" title="…" width="1440" height="1080">.
const frames = new Map();
for (const m of template.matchAll(/about:blank#([0-9a-f-]{36})" title="([^"]+)" width="(\d+)" height="(\d+)"/g)) {
  frames.set(m[1], { title: m[2], width: Number(m[3]), height: Number(m[4]) });
}

rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, "assets"), { recursive: true });
fonts();

const boards = [];
for (const [index, id] of order.entries()) {
  const frame = frames.get(id);
  let html = decode(manifest[id]).toString("utf8");
  const inner = block(html, "manifest");
  if (inner) {
    // A page that is a bundle: its template, with each asset id replaced by the file the asset is saved to.
    html = block(html, "template");
    for (const [assetId, entry] of Object.entries(inner)) {
      const bytes = decode(entry);
      const name = `assets/${createHash("sha1").update(bytes).digest("hex").slice(0, 10)}.js`;
      writeFileSync(join(out, name), bytes);
      html = html.split(assetId).join(name);
    }
  }
  html = html.replace(/https:\/\/fonts\.googleapis\.com\/css2\?[^"']*/g, "fonts.css");
  const file = `${String(index).padStart(2, "0")}-${slug(frame.title)}.html`;
  writeFileSync(join(out, file), html);
  boards.push({ file, ...frame });
}
writeFileSync(join(out, "boards.json"), `${JSON.stringify(boards, null, 2)}\n`);
console.log(`${String(boards.length)} boards in ${out}`);
