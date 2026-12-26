// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import Layout from "../app/routes/docs/layout";
import English from "../app/routes/docs/install";
import Arabic from "../app/routes/docs-ar/install";

afterEach(cleanup);

describe.each([
  { path: "/docs/install/", Page: English, install: "Install it", attempt: "Just want to try it?" },
  { path: "/ar/docs/install/", Page: Arabic, install: "ثبّته", attempt: "تريد تجربته فقط؟" },
])("the install guide at $path", ({ path, Page, install, attempt }) => {
  it("installs with uv first, then offers uvx to try it", async () => {
    const router = createMemoryRouter(
      [{ path, element: <Layout />, children: [{ index: true, element: <Page /> }] }],
      { initialEntries: [path] },
    );
    render(<RouterProvider router={router} />);
    const first = await screen.findByRole("heading", { level: 2, name: install });
    const second = screen.getByRole("heading", { level: 2, name: attempt });
    expect(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const commands = [...document.querySelectorAll("pre")].map((pre) => pre.textContent!.trim());
    expect(commands.slice(0, 2)).toEqual(["uv tool install tether-hub\ntether", "uvx tether-hub"]);
  });
});
