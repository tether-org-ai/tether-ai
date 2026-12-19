// @vitest-environment jsdom
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { Screen } from "../app/components/docs/Screen";

// Every screenshot in the docs needs words for people who cannot see it, a caption, and its size so the page does not jump.
const ROUTES = join(__dirname, "..", "app", "routes");
const ASSETS = join(__dirname, "..", "app", "assets", "screens");

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => (statSync(join(dir, f)).isDirectory() ? files(join(dir, f)) : [join(dir, f)]));
}

const used = files(ROUTES)
  .filter((f) => f.endsWith(".tsx"))
  .flatMap((f) => [...readFileSync(f, "utf8").matchAll(/<Screen\b([\s\S]*?)\/>/g)].map((m) => ({ file: f, props: m[1] ?? "" })));

describe("screenshots in the docs", () => {
  afterEach(cleanup);

  it("are used on the tour and in the guides", () => {
    const where = (name: string) => used.filter((u) => u.props.includes(name)).map((u) => u.file.split("routes/")[1]);
    expect(where("sessionsList")).toEqual(expect.arrayContaining(["docs/tour.tsx", "docs/first-run.tsx"]));
    expect(where("sendReview")).toContain("docs/guides/move-sessions.tsx");
    expect(where("shareSession")).toContain("docs/guides/share-sessions.tsx");
    expect(where("addShared")).toContain("docs/guides/share-sessions.tsx");
    expect(where("search")).toEqual(expect.arrayContaining(["docs/tour.tsx", "docs/guides/find-sessions.tsx"]));
    expect(where("skills")).toContain("docs/guides/skills.tsx");
    expect(where("mcpServers")).toContain("docs/guides/mcp-servers.tsx");
    expect(where("accounts")).toContain("docs/guides/accounts.tsx");
    expect(where("sessionPrune")).toEqual(expect.arrayContaining(["docs/guides/prune-and-fork.tsx", "docs/guides/read-sessions.tsx"]));
  });

  it("each have alt text, a caption, and a width and a height", () => {
    expect(used.length).toBeGreaterThanOrEqual(14);
    for (const { file, props } of used) {
      const alt = /alt="([^"]+)"/.exec(props)?.[1] ?? "";
      expect(alt.length, `${file} alt`).toBeGreaterThan(30);
      expect(/caption="([^"]{20,})"/.test(props), `${file} caption`).toBe(true);
      expect(/width=\{\d+\}/.test(props) && /height=\{\d+\}/.test(props), `${file} size`).toBe(true);
    }
  });

  it("are small enough to load quickly", () => {
    for (const f of readdirSync(ASSETS).filter((f) => f.endsWith(".webp"))) {
      expect(statSync(join(ASSETS, f)).size, f).toBeLessThan(120 * 1024);
    }
  });

  it("open full size when chosen, and close again with Escape", async () => {
    const user = userEvent.setup();
    render(<Screen src="/x.webp" width={1183} height={701} alt="The Sessions screen with a list of conversations" caption="Every session in one list." />);
    expect(screen.queryByRole("dialog")).toBeNull();
    await user.click(screen.getByRole("button", { name: /Sessions screen.*Open full size/ }));
    const dialog = screen.getByRole("dialog", { name: "Every session in one list." });
    expect(dialog.querySelector("img")!.getAttribute("width")).toBe("1183");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
