// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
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
  it("says what Tether.ai is and offers the docs and GitHub", () => {
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("One cord through all your coding agents");
    expect(screen.getAllByRole("link", { name: "Read the docs" })[0]!.getAttribute("href")).toBe("/tether-ai/docs/");
    expect(screen.getAllByRole("link", { name: "View on GitHub" })[0]!.getAttribute("href")).toBe(
      "https://github.com/tether-org-ai/tether-ai",
    );
  });

  it("shows the Sessions screen with a description, its size and first priority", () => {
    const image = screen.getByRole("img", { name: /Sessions screen/ });
    expect(image.getAttribute("width")).toBe("1183");
    expect(image.getAttribute("height")).toBe("717");
    expect(image.getAttribute("fetchpriority")).toBe("high");
    expect(screen.getByText(/Every conversation on your computer in one list/)).toBeTruthy();
  });
});
