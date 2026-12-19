// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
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
    expect(screen.getByRole("radiogroup", { name: "Theme" })).toBeTruthy();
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

describe("theme switch", () => {
  let systemDark = false;
  let listeners: Array<() => void> = [];
  const setSystem = (dark: boolean) => {
    systemDark = dark;
    listeners.forEach((l) => l());
  };

  beforeEach(() => {
    localStorage.clear();
    systemDark = false;
    listeners = [];
    document.documentElement.dataset.theme = "light";
    window.matchMedia = ((query: string) => ({
      get matches() {
        return systemDark;
      },
      media: query,
      addEventListener: (_: string, l: () => void) => listeners.push(l),
      removeEventListener: (_: string, l: () => void) => (listeners = listeners.filter((x) => x !== l)),
    })) as never;
  });
  afterEach(cleanup);

  const option = (name: string) => screen.getByRole("radio", { name });

  it("offers System, Light and Dark, with System chosen until the visitor picks one", () => {
    render(<ThemeToggle />);
    expect(["System", "Light", "Dark"].map((n) => option(n).getAttribute("aria-checked"))).toEqual(["true", "false", "false"]);
    expect(localStorage.getItem(THEME_KEY)).toBeNull();
  });

  it("pins Light or Dark, remembers the choice and reports it", () => {
    render(<ThemeToggle />);
    fireEvent.click(option("Dark"));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
    expect(option("Dark").getAttribute("aria-checked")).toBe("true");
    expect(option("System").getAttribute("aria-checked")).toBe("false");
    fireEvent.click(option("Light"));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });

  it("follows the system live while on System, and ignores it once a theme is pinned", () => {
    render(<ThemeToggle />);
    act(() => setSystem(true));
    expect(document.documentElement.dataset.theme).toBe("dark");
    act(() => setSystem(false));
    expect(document.documentElement.dataset.theme).toBe("light");
    fireEvent.click(option("Light"));
    act(() => setSystem(true));
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("goes back to following the system, and forgets the pinned choice", () => {
    localStorage.setItem(THEME_KEY, "light");
    systemDark = true;
    render(<ThemeToggle />);
    expect(option("Light").getAttribute("aria-checked")).toBe("true");
    fireEvent.click(option("System"));
    expect(localStorage.getItem(THEME_KEY)).toBeNull();
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("has one button for narrow screens that steps through System, Light and Dark", () => {
    render(<ThemeToggle />);
    const cycle = () => document.querySelector<HTMLButtonElement>("[data-theme-cycle]")!;
    expect(cycle().getAttribute("aria-label")).toBe("Theme: System. Switch to Light");
    fireEvent.click(cycle());
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(cycle().getAttribute("aria-label")).toBe("Theme: Light. Switch to Dark");
    fireEvent.click(cycle());
    expect(document.documentElement.dataset.theme).toBe("dark");
    fireEvent.click(cycle());
    expect(cycle().getAttribute("aria-label")).toBe("Theme: System. Switch to Light");
    expect(localStorage.getItem(THEME_KEY)).toBeNull();
  });

  it("re-reads the system when it mounts, in case it changed while the page loaded", () => {
    document.documentElement.dataset.theme = "light";
    systemDark = true;
    render(<ThemeToggle />);
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("moves between the options with the arrow keys", () => {
    render(<ThemeToggle />);
    fireEvent.keyDown(option("System"), { key: "ArrowRight" });
    expect(option("Light").getAttribute("aria-checked")).toBe("true");
    fireEvent.keyDown(option("Light"), { key: "ArrowLeft" });
    expect(option("System").getAttribute("aria-checked")).toBe("true");
  });
});
