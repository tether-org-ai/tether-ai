// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import Layout from "../app/routes/docs/layout";
import English from "../app/routes/docs/install";
import Arabic from "../app/routes/docs-ar/install";

afterEach(cleanup);

describe.each([
  { path: "/docs/install/", Page: English, install: "Install it", attempt: "Just want to try it?", pip: "Install it with pip" },
  { path: "/ar/docs/install/", Page: Arabic, install: "ثبّته", attempt: "تريد تجربته فقط؟", pip: "ثبّته بـ pip" },
])("the install guide at $path", ({ path, Page, install, attempt, pip }) => {
  it("installs with uv first, then offers uvx to try it, then pip", async () => {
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
    const third = screen.getByRole("heading", { level: 2, name: pip });
    expect(second.compareDocumentPosition(third) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(commands[2]).toBe("python3 -m venv ~/tether-env\n~/tether-env/bin/pip install tether-hub\n~/tether-env/bin/tether");
  });
});
