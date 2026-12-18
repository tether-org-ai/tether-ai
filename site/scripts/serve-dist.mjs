// Serves dist/ the way GitHub Pages does: under /tether-ai/, a folder without its slash redirects, 404.html for the rest.
import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, normalize, resolve, sep } from "node:path";

const root = resolve(process.argv[2] ?? "dist");
const port = Number(process.argv[3] ?? 4321);
const BASE = "/tether-ai/";
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".mjs": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".webp": "image/webp",
  ".woff2": "font/woff2",
  ".json": "application/json",
  ".xml": "application/xml",
  ".txt": "text/plain; charset=utf-8",
  ".wasm": "application/wasm",
};

const info = (path) => stat(path).catch(() => null);

function send(res, status, file) {
  res.writeHead(status, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" });
  createReadStream(file).pipe(res);
}

createServer(async (req, res) => {
  const { pathname, search } = new URL(req.url, "http://localhost");
  const path = normalize(join(root, decodeURIComponent(pathname.slice(BASE.length))));
  if (!pathname.startsWith(BASE) || !(path === root || path.startsWith(root + sep))) return send(res, 404, join(root, "404.html"));
  const found = await info(path);
  if (found?.isDirectory()) {
    if (!pathname.endsWith("/")) return void res.writeHead(301, { location: `${pathname}/${search}` }).end();
    const index = join(path, "index.html");
    if (await info(index)) return send(res, 200, index);
  } else if (found) {
    return send(res, 200, path);
  }
  send(res, 404, join(root, "404.html"));
}).listen(port, "127.0.0.1", () => console.log(`http://127.0.0.1:${port}${BASE}`));
