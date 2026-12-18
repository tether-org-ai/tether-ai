// Lays React Router's output out as the root of the GitHub Pages site, which serves this folder *as* /tether-ai/.
import { copyFile, cp, mkdir, readdir, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { close, createIndex } from "pagefind";

export async function assemble({ buildDir, outDir, basename, siteUrl, paths }) {
  const client = join(buildDir, "client");
  const base = basename.replace(/^\/|\/$/g, "");
  await rm(outDir, { recursive: true, force: true });
  await mkdir(outDir, { recursive: true });

  // Vite's assets and the public files sit beside the pages; client/index.html is the SPA fallback.
  for (const entry of await readdir(client)) {
    if (entry === base || entry === "index.html" || entry.startsWith(".")) continue;
    await cp(join(client, entry), join(outDir, entry), { recursive: true });
  }
  await cp(join(client, base), outDir, { recursive: true });
  // The fallback can start the router at any address, so it is what Pages serves for unknown ones.
  await copyFile(join(client, "index.html"), join(outDir, "404.html"));

  const locs = paths
    .filter((path) => path !== "/404/")
    .map((path) => `  <url><loc>${siteUrl}${path.slice(1)}</loc></url>`)
    .join("\n");
  await writeFile(
    join(outDir, "sitemap.xml"),
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${locs}\n</urlset>\n`,
  );
}

/** The search index over the built docs pages (those with data-pagefind-body), written to outDir/pagefind/. */
export async function buildSearchIndex(outDir) {
  const check = ({ errors }) => {
    if (errors.length) throw new Error(`Pagefind: ${errors.join(", ")}`);
  };
  const { index, errors } = await createIndex();
  check({ errors });
  check(await index.addDirectory({ path: outDir }));
  check(await index.writeFiles({ outputPath: join(outDir, "pagefind") }));
  await close();
}

/** The router paths of the built pages: "/", "/docs/", … */
export async function pagePaths(dir, prefix = "/") {
  const entries = await readdir(dir, { withFileTypes: true });
  const own = entries.some((e) => e.name === "index.html") ? [prefix] : [];
  const nested = await Promise.all(
    entries.filter((e) => e.isDirectory()).map((e) => pagePaths(join(dir, e.name), `${prefix}${e.name}/`)),
  );
  return [...own, ...nested.flat().sort()];
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const basename = "/tether-ai/";
  await assemble({
    buildDir: "build",
    outDir: "dist",
    basename,
    siteUrl: `https://tether-org-ai.github.io${basename}`,
    paths: await pagePaths(join("build/client", basename)),
  });
  await buildSearchIndex("dist");
  console.log("dist/ is ready for GitHub Pages");
}
