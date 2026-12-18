// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { SiteFooter } from "../app/components/SiteFooter";
import { SiteHeader } from "../app/components/SiteHeader";
import { violations } from "./a11y";

const RELEASES = "https://github.com/tether-org-ai/tether-ai/releases";

const renderShell = () =>
  render(
    <MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/"]}>
      <SiteHeader />
      <SiteFooter />
    </MemoryRouter>,
  );

afterEach(cleanup);

describe("site shell", () => {
  it("has the header links in order, with the changelog on GitHub Releases", () => {
    renderShell();
    const nav = screen.getByRole("navigation", { name: "Main" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((a) => a.textContent)).toEqual(["Features", "Install", "Privacy", "Docs", "Changelog"]);
    expect(links[4]!.getAttribute("href")).toBe(RELEASES);
    expect(links[1]!.getAttribute("href")).toBe("/tether-ai/#install");
    expect(links[0]!.getAttribute("href")).toBe("/tether-ai/#features");
    expect(screen.getByRole("link", { name: "Tether.ai home" }).getAttribute("href")).toBe("/tether-ai/");
  });

  it("says in the footer that the project is not affiliated with the agents' makers", () => {
    renderShell();
    const footer = screen.getByRole("contentinfo");
    expect(footer.textContent).toContain("Tether.ai is an independent project, not affiliated with or endorsed by");
    expect(within(footer).getByRole("link", { name: "Changelog" }).getAttribute("href")).toBe(RELEASES);
  });

  it("passes axe", async () => {
    const { container } = renderShell();
    expect(await violations(container)).toEqual([]);
  });
});
