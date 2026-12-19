// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import Home from "../app/routes/home";

beforeEach(() => {
  render(
    <MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/"]}>
      <Home />
    </MemoryRouter>,
  );
});
afterEach(cleanup);

describe("home hero", () => {
  it("has one h1 that reads as a whole sentence", () => {
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1, name: "Manage sessions, MCPs and skills for the agent you like in one place" })).toBeTruthy();
  });

  it("says in one sentence what the app does", () => {
    expect(screen.getByText(/puts every coding agent's conversations, skills and MCP servers in one app/)).toBeTruthy();
  });

  it("says before the stations that it does not run agents, in a few short points", () => {
    const heading = screen.getByRole("heading", { level: 2, name: "It doesn't run your agents" });
    const block = heading.closest("div.cord-text") as HTMLElement;
    expect(within(block).getByText(/isn't another place to launch or chat with agents/)).toBeTruthy();
    expect(within(block).getByText(/Keep using Claude Code, Codex or Desktop exactly as you do today/)).toBeTruthy();
    for (const lead of ["Works on their own files", "Every agent in one place", "Safe by default"]) expect(within(block).getByText(lead)).toBeTruthy();
    // It names no other product, and comes before the first station.
    expect(block.textContent).not.toMatch(/T3/);
    const firstStation = screen.getAllByRole("heading", { level: 3 })[0]!;
    expect(heading.compareDocumentPosition(firstStation) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByText(/What Tether.ai manages|Follow one session down the cord/)).toBeNull();
  });

  it("ends with four questions, each in its own focusable box with the answer in the page", () => {
    const section = screen.getByRole("region", { name: "Questions people ask" });
    expect(section.className).toContain("faq");
    const boxes = within(section).getAllByRole("group");
    expect(boxes).toHaveLength(4);
    for (const box of boxes) {
      expect(box.getAttribute("tabindex")).toBe("0");
      expect(within(box).getByRole("heading", { level: 3 })).toBeTruthy();
      // The answer is real text, so screen readers and search read it even while it is not shown.
      expect(box.querySelector("[data-faq-answer]")!.textContent!.length).toBeGreaterThan(40);
    }
    const questions = boxes.map((box) => within(box).getByRole("heading", { level: 3 }).textContent);
    expect(questions).toEqual([
      "Does it do the same thing as T3 Code?",
      "Which agents does it work with?",
      "Does anything leave my machine?",
      "Does it cost anything?",
    ]);
    // The first answer says what each one is, and claims nothing about what the other lacks.
    const first = boxes[0]!.querySelector("[data-faq-answer]")!.textContent!;
    expect(first).toMatch(/front end for running agents/);
    expect(first).toMatch(/Tether\.ai doesn't run agents/);
    expect(first).not.toMatch(/doesn't (do|have|offer)|lacks|no cross-agent/i);
    const install = document.getElementById("install")!;
    expect(install.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(section).getByRole("link", { name: "More answers in the docs" }).getAttribute("href")).toBe(
      "/tether-ai/docs/reference/faq/",
    );
  });

  it("offers the install, the docs and GitHub, and says it is MIT licensed", () => {
    expect(screen.getAllByRole("link", { name: "Install" }).some((a) => a.getAttribute("href") === "#install")).toBe(true);
    expect(screen.getAllByRole("link", { name: "Read the docs" })[0]!.getAttribute("href")).toBe("/tether-ai/docs/");
    expect(screen.getAllByRole("link", { name: "View on GitHub" })[0]!.getAttribute("href")).toBe(
      "https://github.com/tether-org-ai/tether-ai",
    );
    const mit = screen.getAllByRole("link", { name: "MIT license" })[0]!;
    expect(mit.getAttribute("href")).toBe("https://github.com/tether-org-ai/tether-ai/blob/main/LICENSE");
    expect(mit.parentElement!.textContent).toMatch(/Open source under the MIT license/);
  });

  it("shows the Sessions screen with a description, its size and first priority", () => {
    const image = screen.getByRole("img", { name: /Sessions screen/ });
    expect(image.getAttribute("width")).toBe("1183");
    expect(image.getAttribute("height")).toBe("663");
    expect(image.getAttribute("fetchpriority")).toBe("high");
    expect(screen.getByText(/Every conversation on your computer in one list/)).toBeTruthy();
  });

  it("has the install section after the landing, with a link to the guide", () => {
    const install = screen.getByRole("region", { name: "Install Tether.ai" });
    expect(install.id).toBe("install");
    expect(within(install).getByRole("link", { name: "install guide" }).getAttribute("href")).toBe("/tether-ai/docs/install/");
  });
});
