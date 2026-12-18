import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const build = resolve(import.meta.dirname, "../build/client");

describe.skipIf(!existsSync(build))("React Router build", () => {
  it.each(["tether-ai/index.html", "tether-ai/docs/index.html"])("renders %s under the base path", (file) => {
    const html = readFileSync(resolve(build, file), "utf8");
    expect(html).toContain("<h1");
    expect(html).toMatch(/["']\/tether-ai\/assets\//);
  });
});
