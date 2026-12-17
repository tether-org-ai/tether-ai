// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AgentBand } from "../app/components/AgentBand";
import { agents } from "../app/content/agents";

afterEach(cleanup);

describe("agent band", () => {
  it("names all nine agents once for screen readers", () => {
    render(<AgentBand />);
    const band = screen.getByRole("region", { name: "Supported agents" });
    const items = within(band).getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual(agents.map((a) => a.name));
    expect(band.querySelector('ul[aria-hidden="true"]')!.children).toHaveLength(9);
  });
});
