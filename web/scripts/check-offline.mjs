// The app talks to nothing outside (SDD 15, NFR-PRIV-01): the fonts are bundled. This fails the build when a font
// host, or any other web address a page would load from, is in what `vite build` made.
//
//   node scripts/check-offline.mjs        (runs at the end of `pnpm build`)

import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const dist = resolve(dirname(fileURLToPath(import.meta.url)), "../dist");
const HOSTS =
  /fonts\.googleapis\.com|fonts\.gstatic\.com|use\.typekit\.net|cdnjs\.cloudflare\.com|cdn\.jsdelivr\.net|unpkg\.com/;

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const found = files(dist).filter((file) => /\.(html|css|js|svg)$/.test(file) && HOSTS.test(readFileSync(file, "utf8")));
if (found.length > 0) {
  console.error(`The build asks an outside host for something:\n${found.map((f) => `  ${f}`).join("\n")}`);
  process.exit(1);
}
console.log(`offline check: no outside font or script host in ${String(files(dist).length)} built files`);
