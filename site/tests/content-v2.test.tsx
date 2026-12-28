// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { InstallSection } from "../app/components/InstallSection";
import { Rich } from "../app/components/Rich";
import { agents } from "../app/content/agents";
import { guessSystem, INSTALL, METHODS, SYSTEMS } from "../app/content/install";
import { stations } from "../app/content/stations";
import { ar as arabic } from "../app/i18n/ar";

afterEach(cleanup);

describe("station text", () => {
  it("is short, and each station says what it does in its title", () => {
    expect(stations.map((s) => s.title)).toEqual([
      "Continue a session in another agent",
      "Send a session to your teammate with one click",
      "Find any conversation",
      "Read them all the same way",
      "Compare skills and MCP servers",
      "Undo any change",
    ]);
    for (const s of stations) expect(s.body.length).toBeLessThanOrEqual(190);
  });
});

describe("agent names in text", () => {
  it("shows a logo beside each agent's name, and reads Cursor CLI as one agent", () => {
    const { container } = render(<p><Rich>Start in Claude, finish in Cursor CLI or Codex.</Rich></p>);
    const marks = [...container.querySelectorAll("span")].map((s) => s.textContent);
    expect(marks).toEqual(["Claude", "Cursor CLI", "Codex"]);
    expect(container.querySelectorAll("svg")).toHaveLength(3);
    expect(container.textContent).toBe("Start in Claude, finish in Cursor CLI or Codex.");
  });

  it("knows every agent, so none is left as plain text", () => {
    const text = agents.map((a) => a.name).join(", ");
    const { container } = render(<p><Rich>{text}</Rich></p>);
    expect(container.querySelectorAll("svg")).toHaveLength(agents.length);
  });
});

describe("install", () => {
  it("has commands for each of the nine combinations, and uv installs Tether.ai the same way everywhere", () => {
    for (const m of METHODS) for (const s of SYSTEMS) expect(INSTALL[m.id][s.id].length).toBeGreaterThan(1);
    for (const s of SYSTEMS)
      expect(INSTALL.uv[s.id].slice(1).map((step) => step.code)).toEqual(["uv tool install tether-hub", "tether"]);
    expect(INSTALL.uv.windows[0]!.code).toMatch(/install\.ps1/);
    expect(INSTALL.docker.windows[0]!.code).toMatch(/curl\.exe/);
    expect(INSTALL.docker.macos[1]!.note).toMatch(/Claude Desktop/);
  });

  it("offers pip between uv and Docker, in an environment of its own: many systems refuse a bare pip install", () => {
    expect(METHODS.map((m) => m.label)).toEqual(["uv", "pip", "Docker"]);
    for (const s of ["linux", "macos"] as const)
      expect(INSTALL.pip[s].map((step) => step.code)).toEqual([
        "python3 -m venv ~/tether-env",
        "~/tether-env/bin/pip install tether-hub",
        "~/tether-env/bin/tether",
      ]);
    expect(INSTALL.pip.windows.map((step) => step.code)).toEqual([
      'py -m venv "$env:USERPROFILE\\tether-env"',
      '& "$env:USERPROFILE\\tether-env\\Scripts\\pip" install tether-hub',
      '& "$env:USERPROFILE\\tether-env\\Scripts\\tether"',
    ]);
    for (const s of SYSTEMS) expect(INSTALL.pip[s.id][0]!.note).toContain("Python 3.11 or later");
  });

  it("has every step title and note in Arabic", () => {
    const steps = METHODS.flatMap((m) => SYSTEMS.flatMap((s) => INSTALL[m.id][s.id]));
    for (const step of steps) {
      expect(arabic.install.titles).toHaveProperty([step.title]);
      if (step.note) expect(arabic.install.notes).toHaveProperty([step.note]);
    }
  });

  it("guesses the system from the browser", () => {
    expect(guessSystem("Mozilla/5.0 (Windows NT 10.0; Win64; x64)")).toBe("windows");
    expect(guessSystem("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)")).toBe("macos");
    expect(guessSystem("Mozilla/5.0 (X11; Linux x86_64)")).toBe("linux");
  });

  it("shows one panel at a time and switches with the tabs and the arrow keys", () => {
    render(<MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/"]}><InstallSection /></MemoryRouter>);
    const visible = () => [...document.querySelectorAll<HTMLElement>("[role=tabpanel]")].filter((p) => !p.hidden);
    expect(document.querySelectorAll("[role=tabpanel]")).toHaveLength(9);
    expect(visible()).toHaveLength(1);
    fireEvent.click(screen.getByRole("tab", { name: "Docker" }));
    expect(visible()[0]!.id).toBe("install-docker-linux");
    const windows = screen.getByRole("tab", { name: "Windows" });
    fireEvent.click(windows);
    expect(visible()[0]!.textContent).toContain("curl.exe");
    fireEvent.keyDown(windows, { key: "ArrowLeft" });
    expect(screen.getByRole("tab", { name: "macOS" }).getAttribute("aria-selected")).toBe("true");
    expect(visible()[0]!.id).toBe("install-docker-macos");
  });
});
