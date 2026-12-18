// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AgentBand } from "../app/components/AgentBand";
import { agents } from "../app/content/agents";

afterEach(cleanup);

describe("agent band", () => {
  it("names all nine agents once for screen readers", () => {
    render(<AgentBand />);
    const band = screen.getByRole("region", { name: "Works with the most popular coding agents" });
    const items = within(band).getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual(agents.map((a) => a.name));
    expect(band.querySelector('ul[aria-hidden="true"]')!.children).toHaveLength(9);
  });

  it("has no strip or pills around the logos", () => {
    render(<AgentBand />);
    const band = screen.getByRole("region");
    expect(band.className).not.toMatch(/\bbg-/);
    for (const li of band.querySelectorAll("li")) expect(li.className).not.toMatch(/border|rounded|\bbg-/);
  });
});
