// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { stations } from "../app/content/stations";
import Home from "../app/routes/home";
import { violations } from "./a11y";

let container: HTMLElement;
beforeEach(() => {
  ({ container } = render(
    <MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/"]}>
      <Home />
    </MemoryRouter>,
  ));
});
afterEach(cleanup);

describe("stations", () => {
  it("shows the six features in order, alternating right and left", () => {
    const found = [...container.querySelectorAll<HTMLElement>("[data-station]")];
    expect(found.map((el) => within(el).getByRole("heading", { level: 3 }).textContent)).toEqual(
      stations.map((s) => (s.beta ? `${s.title} Beta` : s.title)),
    );
    expect(stations).toHaveLength(6);
    expect(found.map((el) => el.dataset.side)).toEqual(["right", "left", "right", "left", "right", "left"]);
  });

  it("describes each illustration and puts no working controls in it", () => {
    const figures = [...container.querySelectorAll("[data-station] figure")];
    expect(figures).toHaveLength(6);
    for (const figure of figures) {
      expect(figure.getAttribute("aria-label")!.length).toBeGreaterThan(20);
      expect(figure.querySelector("button, input, select, a")).toBeNull();
      expect(figure.firstElementChild!.getAttribute("aria-hidden")).toBe("true");
    }
  });

  it("ends with the privacy band and the landing", () => {
    const privacy = screen.getByRole("region", { name: "Nothing leaves your machine" });
    expect(within(privacy).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "No cloud, no tracking",
      "Credentials stay closed",
      "A snapshot before every change",
    ]);
    expect(screen.getByRole("heading", { level: 2, name: "It lands where you need it" })).toBeTruthy();
  });

  it("passes axe", async () => {
    expect(await violations(container)).toEqual([]);
  });
});
