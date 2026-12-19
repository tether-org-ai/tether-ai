import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { INSTALL } from "../app/content/install";

// The Compose file makes the data folder itself (an init service gives it to the user), so no page asks for a mkdir.
describe("the Docker install steps", () => {
  it("do not ask for the data folder to be created by hand, on any system", () => {
    for (const system of ["linux", "macos", "windows"] as const) {
      const steps = INSTALL.docker[system];
      expect(steps[0]!.title).toBe("Download the Compose file");
      for (const step of steps) expect(step.code).not.toMatch(/mkdir/);
    }
    expect(INSTALL.docker.windows[0]!.code).toContain("$env:HOME = $env:USERPROFILE");
  });

  it("are not contradicted by the install page or the Docker guide", () => {
    const routes = join(__dirname, "..", "app", "routes", "docs");
    for (const file of ["install.tsx", "guides/docker.tsx"]) {
      const text = readFileSync(join(routes, file), "utf8");
      expect(text, file).not.toMatch(/mkdir/);
      expect(text, file).not.toMatch(/Create the data folder|Create <Path>~\/\.tether<\/Path>/);
    }
    expect(readFileSync(join(routes, "guides/docker.tsx"), "utf8")).toContain("service_completed_successfully");
  });
});
