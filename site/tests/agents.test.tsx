// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AgentLogo } from "../app/components/AgentLogo";
import { agents, type LogoId } from "../app/content/agents";

const LOGOS: LogoId[] = ["claude", "codex", "cursor", "opencode", "antigravity", "copilot"];
const DARK: LogoId[] = ["codex", "cursor", "opencode", "copilot"];

afterEach(cleanup);

describe("agents", () => {
  it("lists the nine agents in band order with unique slugs", () => {
    expect(agents.map((a) => a.name)).toEqual([
      "Claude", "Codex", "Cursor", "Cursor CLI", "OpenCode", "Antigravity", "Antigravity CLI", "Copilot CLI", "Copilot",
    ]);
    expect(agents.map((a) => a.slug)).toEqual([
      "claude", "codex", "cursor", "cursor-cli", "opencode", "antigravity", "antigravity-cli", "copilot-cli", "copilot",
    ]);
    for (const a of agents) expect(LOGOS).toContain(a.logo);
  });

  it.each(LOGOS)("draws the %s mark hidden from screen readers, at the size asked for", (id) => {
    const { container } = render(<AgentLogo id={id} size={22} />);
    const svg = container.querySelector("svg")!;
    expect(svg.getAttribute("aria-hidden")).toBe("true");
    expect(svg.getAttribute("width")).toBe("22");
    if (id === "antigravity") return;
    expect(svg.querySelector("path")!.getAttribute("d")!.length).toBeGreaterThan(10);
  });

  it("draws antigravity as the brand file, with its four colours", () => {
    const { container } = render(<AgentLogo id="antigravity" />);
    const href = container.querySelector("image")!.getAttribute("href")!;
    expect(href.startsWith("data:image/svg+xml")).toBe(true);
    const svg = decodeURIComponent(href.replace(/^data:image\/svg\+xml[^,]*,/, ""));
    for (const colour of ["#3186FF", "#FFE432", "#FC413D", "#00B95C"]) expect(svg).toContain(colour);
  });

  it("draws copilot with its face, not only its outline, and opencode with its inner block", () => {
    const copilot = render(<AgentLogo id="copilot" />).container.querySelector("path")!.getAttribute("d")!;
    expect(copilot.match(/[Mm]/g)!.length).toBeGreaterThanOrEqual(6);
    expect(render(<AgentLogo id="opencode" />).container.querySelectorAll("path").length).toBe(2);
  });

  it.each(DARK)("draws %s in white on dark surfaces", (id) => {
    const { container } = render(<AgentLogo id={id} onDark />);
    expect(container.querySelector("path")!.style.fill).toBe("rgb(255, 255, 255)");
  });

  it.each(DARK)("draws %s in the theme's ink by default, so it shows in both themes", (id) => {
    const { container } = render(<AgentLogo id={id} />);
    expect(container.querySelector("path")!.style.fill).toBe("var(--c-ink)");
  });
});

describe("agent facts", () => {
  it.each(agents.map((a) => [a.name, a] as const))("%s has its folders on all three systems and what is read, changed and never opened", (_, a) => {
    for (const folders of [a.folders.linux, a.folders.macos, a.folders.windows]) expect(folders.length).toBeGreaterThan(0);
    for (const list of [a.reads, a.changes, a.neverOpens, a.limits]) expect(list.length).toBeGreaterThan(0);
  });

  it("gives Windows folders as Windows paths", () => {
    for (const a of agents) for (const folder of a.folders.windows) expect(folder, a.name).toMatch(/^%(USERPROFILE|APPDATA)%\\/);
  });
});
