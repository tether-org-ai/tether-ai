// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import type { ComponentType } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { pages } from "../app/site-map";
import { violations } from "./a11y";

const modules = import.meta.glob<{ default: ComponentType }>("../app/routes/docs/**/*.tsx");
const docs = pages.filter((p) => p.section !== "site");

afterEach(cleanup);

// Every docs page, so a new page is checked without anyone adding it here.
describe.each(docs)("$id", ({ id, path, file, title, beta }) => {
  it("has its title, an On this page list matching its headings, and passes axe", async () => {
    const { default: Page } = await modules[`../app/${file}`]!();
    const { container } = render(
      <MemoryRouter basename="/tether-ai/" initialEntries={[`/tether-ai${path}`]}>
        <Page />
      </MemoryRouter>,
    );
    expect([...container.querySelectorAll("h1")].map((h) => h.textContent)).toEqual([beta ? `${title} Beta` : title]);
    const headings = [...container.querySelectorAll("article h2, article h3")].map((h) => `#${h.id} ${h.textContent!.replace(/ Beta$/, "")}`);
    const toc = [...container.querySelectorAll('nav[aria-label="On this page"] a')].map(
      (a) => `${a.getAttribute("href")!.replace(/^[^#]*/, "")} ${a.textContent}`,
    );
    expect(toc, id).toEqual(headings);
    expect(await violations(container)).toEqual([]);
  });
});
