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

  it("goes from the hero straight to the stations, with no visible intro, and keeps the heading order", () => {
    expect(screen.queryByText(/What Tether.ai manages|Follow one session down the cord/)).toBeNull();
    expect(screen.getByRole("heading", { level: 2, name: "What Tether.ai does" }).className).toContain("sr-only");
    expect(screen.getAllByRole("heading", { level: 3 }).length).toBeGreaterThanOrEqual(6);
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
    expect(image.getAttribute("height")).toBe("717");
    expect(image.getAttribute("fetchpriority")).toBe("high");
    expect(screen.getByText(/Every conversation on your computer in one list/)).toBeTruthy();
  });

  it("has the install section after the landing, with a link to the guide", () => {
    const install = screen.getByRole("region", { name: "Install Tether.ai" });
    expect(install.id).toBe("install");
    expect(within(install).getByRole("link", { name: "install guide" }).getAttribute("href")).toBe("/tether-ai/docs/install/");
  });
});
