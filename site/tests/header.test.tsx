// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { SiteHeader } from "../app/components/SiteHeader";
import { ThemeToggle } from "../app/components/ThemeToggle";
import { formatCount } from "../app/stars";
import { THEME_KEY } from "../app/theme";

afterEach(cleanup);

describe("formatCount", () => {
  it.each([[0, "0"], [999, "999"], [1000, "1k"], [1234, "1.2k"], [9999, "10k"], [12500, "13k"]])("%i is %s", (count, text) => {
    expect(formatCount(count)).toBe(text);
  });
});

describe("header", () => {
  beforeEach(() => {
    render(
      <MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/"]}>
        <SiteHeader />
      </MemoryRouter>,
    );
  });

  it("has a GitHub button with the star count, and the theme switch", () => {
    const github = screen.getByRole("link", { name: /^GitHub/ });
    expect(github.getAttribute("href")).toBe("https://github.com/tether-org-ai/tether-ai");
    expect(github.textContent).toMatch(/GitHub\d+(k)?\d+ stars?/);
    expect(screen.getByRole("button", { name: "Dark mode" })).toBeTruthy();
  });

  it("opens the menu, and Escape closes it and returns focus to the button", () => {
    const menu = screen.getByRole("button", { name: "Menu" });
    expect(menu.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(menu);
    expect(menu.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getAllByRole("navigation", { name: "Main" })).toHaveLength(2);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(menu.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(menu);
  });
});

describe("theme toggle", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.dataset.theme = "light";
    window.matchMedia = ((query: string) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} })) as never;
  });

  it("switches the theme, remembers the choice and reports its state", () => {
    render(<ThemeToggle />);
    const toggle = screen.getByRole("button", { name: "Dark mode" });
    expect(toggle.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(toggle);
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
    expect(toggle.getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(toggle);
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });
});
