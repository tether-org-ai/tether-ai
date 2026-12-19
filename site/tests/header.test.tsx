// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { SiteHeader } from "../app/components/SiteHeader";
import { LanguageToggle } from "../app/components/LanguageToggle";
import { ThemeToggle } from "../app/components/ThemeToggle";
import { LANG_KEY } from "../app/i18n/locale";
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

  it("has a GitHub button with the star count, one theme button and a language button", () => {
    const github = screen.getByRole("link", { name: /^GitHub/ });
    expect(github.getAttribute("href")).toBe("https://github.com/tether-org-ai/tether-ai");
    expect(github.textContent).toMatch(/GitHub\d+(k)?\d+ stars?/);
    expect(screen.queryByRole("radiogroup")).toBeNull();
    expect(screen.getByRole("button", { name: /^Switch to (dark|light) theme$/ })).toBeTruthy();
    expect(screen.getByRole("link", { name: "العربية" }).getAttribute("href")).toBe("/tether-ai/ar/");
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

describe("theme button", () => {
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

  const button = () => screen.getByRole("button", { name: /^Switch to (dark|light) theme$/ });

  it("follows the system and saves nothing until the visitor clicks", () => {
    render(<ThemeToggle />);
    expect(button().getAttribute("aria-label")).toBe("Switch to dark theme");
    expect(localStorage.getItem(THEME_KEY)).toBeNull();
    act(() => setSystem(true));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(button().getAttribute("aria-label")).toBe("Switch to light theme");
    act(() => setSystem(false));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBeNull();
  });

  it("switches to the other theme on a click, remembers it, and then ignores the system", () => {
    render(<ThemeToggle />);
    fireEvent.click(button());
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
    expect(button().getAttribute("aria-label")).toBe("Switch to light theme");
    act(() => setSystem(true));
    act(() => setSystem(false));
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("goes back to following the system when the click lands on the theme the system has", () => {
    render(<ThemeToggle />);
    fireEvent.click(button()); // dark, pinned, while the system is light
    fireEvent.click(button()); // light is what the system has: nothing needs saving
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBeNull();
    act(() => setSystem(true));
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("unpins a theme that the system now has, and pins the other when the two differ", () => {
    localStorage.setItem(THEME_KEY, "light");
    systemDark = true;
    render(<ThemeToggle />);
    expect(document.documentElement.dataset.theme).toBe("light");
    fireEvent.click(button()); // dark is the system's own theme
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBeNull();
    fireEvent.click(button()); // light differs from the system
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });

  it("re-reads the system when it mounts, in case it changed while the page loaded", () => {
    document.documentElement.dataset.theme = "light";
    systemDark = true;
    render(<ThemeToggle />);
    expect(document.documentElement.dataset.theme).toBe("dark");
  });
});

describe("language button", () => {
  const at = (path: string) =>
    render(
      <MemoryRouter basename="/tether-ai/" initialEntries={[`/tether-ai${path}`]}>
        <LanguageToggle />
      </MemoryRouter>,
    );

  it("goes from an English page to its Arabic twin", () => {
    at("/privacy/");
    const link = screen.getByRole("link", { name: "العربية" });
    expect(link.getAttribute("href")).toBe("/tether-ai/ar/privacy/");
    expect(link.getAttribute("lang")).toBe("ar");
  });

  it("goes from an English-only page to the Arabic home page", () => {
    at("/docs/contributing/");
    expect(screen.getByRole("link", { name: "العربية" }).getAttribute("href")).toBe("/tether-ai/ar/");
  });

  it("goes from an Arabic page to its English twin", () => {
    at("/ar/privacy/");
    const link = screen.getByRole("link", { name: "English" });
    expect(link.getAttribute("href")).toBe("/tether-ai/privacy/");
    expect(link.getAttribute("lang")).toBe("en");
  });

  it("remembers the language chosen", () => {
    localStorage.clear();
    at("/");
    fireEvent.click(screen.getByRole("link", { name: "العربية" }));
    expect(localStorage.getItem(LANG_KEY)).toBe("ar");
  });
});
