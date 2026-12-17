import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { beforeAll, describe, expect, it } from "vitest";
import { assemble } from "../scripts/assemble.mjs";

function put(root: string, file: string, text = file) {
  mkdirSync(dirname(join(root, file)), { recursive: true });
  writeFileSync(join(root, file), text);
}

describe("assemble", () => {
  const out = join(mkdtempSync(join(tmpdir(), "tether-out-")), "dist");

  beforeAll(async () => {
    const build = mkdtempSync(join(tmpdir(), "tether-build-"));
    put(build, "client/index.html", "spa fallback");
    put(build, "client/tether-ai/index.html", "home");
    put(build, "client/tether-ai/docs/index.html", "docs");
    put(build, "client/assets/app.js");
    put(build, "client/favicon.svg");
    put(build, "client/robots.txt");
    put(out, "stale.txt");
    await assemble({
      buildDir: build,
      outDir: out,
      basename: "/tether-ai/",
      siteUrl: "https://tether-org-ai.github.io/tether-ai/",
      paths: ["/", "/docs/", "/404/"],
    });
  });

  const read = (file: string) => readFileSync(join(out, file), "utf8");

  it("moves pages to the root", () => {
    expect(read("index.html")).toBe("home");
    expect(read("docs/index.html")).toBe("docs");
    expect(existsSync(join(out, "tether-ai"))).toBe(false);
  });

  it("keeps assets and public files", () => {
    for (const file of ["assets/app.js", "favicon.svg", "robots.txt"]) expect(existsSync(join(out, file))).toBe(true);
  });

  it("writes 404.html from the SPA fallback, so the router can take any address", () => {
    expect(read("404.html")).toBe("spa fallback");
  });

  it("starts from an empty folder", () => {
    expect(existsSync(join(out, "stale.txt"))).toBe(false);
  });

  it("lists every page but the not-found one in the sitemap", () => {
    const locs = [...read("sitemap.xml").matchAll(/<loc>(.*?)<\/loc>/g)].map((m) => m[1]);
    expect(locs).toEqual([
      "https://tether-org-ai.github.io/tether-ai/",
      "https://tether-org-ai.github.io/tether-ai/docs/",
    ]);
  });
});
