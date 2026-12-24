// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import DocsLayout from "../app/routes/docs/layout";
import DocsHome from "../app/routes/docs/index";
import { docsNav, prevNext } from "../app/site-map";
import { violations } from "./a11y";

let container: HTMLElement;
beforeEach(() => {
  ({ container } = render(
    <MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/docs/"]}>
      <Routes>
        <Route element={<DocsLayout />}>
          <Route path="/docs/" element={<DocsHome />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  ));
});
afterEach(cleanup);

describe("docs layout", () => {
  it("lists every docs page in the sidebar and marks the current one", () => {
    const sidebar = screen.getByRole("navigation", { name: "Docs" });
    const listed = docsNav().flatMap((g) => g.pages);
    expect(within(sidebar).getAllByRole("link").map((a) => a.textContent)).toEqual(listed.map((p) => (p.beta ? `${p.title} Beta` : p.title)));
    expect(within(sidebar).getByRole("link", { current: "page" }).textContent).toBe("Documentation");
  });

  it("links to the previous and next pages in the navigation's order", () => {
    const { prev, next } = prevNext("docs");
    const pager = screen.queryByRole("navigation", { name: "Previous and next" });
    const names = pager ? within(pager).getAllByRole("link").map((a) => a.textContent) : [];
    expect(names).toEqual([prev && `Previous: ${prev.title}`, next && `Next: ${next.title}`].filter(Boolean));
  });

  it("offers the page's source on GitHub", () => {
    expect(screen.getByRole("link", { name: "Edit this page on GitHub" }).getAttribute("href")).toBe(
      "https://github.com/tether-org-ai/tether-ai/blob/main/site/app/routes/docs/index.tsx",
    );
  });

  it("passes axe", async () => {
    expect(await violations(container)).toEqual([]);
  });
});
