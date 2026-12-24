import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";
import { setTheme } from "./theme";

const root = document.documentElement;
const web = join(dirname(fileURLToPath(import.meta.url)), "../..");

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  delete root.dataset.theme;
});

function signedIn() {
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    "/api/auth/account": () =>
      json({ username: "yasser", created_at: "2026-12-01T10:00:00Z", password_changed_at: "2026-12-01T10:00:00Z" }),
    "/api/auth/sessions": () => json([]),
    ...EMPTY_SESSIONS,
  });
}

/** Runs the script of the page's head as a browser does before it draws anything, and says which theme it set. */
function startUp(stored: string | null | Error): string | undefined {
  const document = { documentElement: { dataset: {} as Record<string, string> } };
  const localStorage = {
    getItem: () => {
      if (stored instanceof Error) throw stored;
      return stored;
    },
  };
  runInNewContext(readFileSync(join(web, "public/theme.js"), "utf8"), { document, localStorage });
  return document.documentElement.dataset.theme;
}

describe("the theme", () => {
  it("is the system's until one is chosen, which is then remembered", () => {
    expect(root.dataset.theme).toBeUndefined();
    setTheme("dark");
    expect(root.dataset.theme).toBe("dark");
    expect(localStorage.getItem("tether.theme")).toBe("dark");
    setTheme("system");
    expect(root.dataset.theme).toBeUndefined();
    expect(localStorage.getItem("tether.theme")).toBeNull();
  });

  it("is set before the page is drawn, so the other theme never flashes", () => {
    expect(startUp("dark")).toBe("dark");
    expect(startUp("light")).toBe("light");
    expect(startUp(null)).toBeUndefined();
    expect(startUp("nonsense")).toBeUndefined();
    expect(startUp(new Error("refused"))).toBeUndefined();
    const html = readFileSync(join(web, "index.html"), "utf8");
    expect(html).toMatch(/<script src="\/theme.js"><\/script>[\s\S]*<\/head>/);
  });

  it("still changes in a browser that refuses to store anything", () => {
    const refuse = () => {
      throw new Error("refused");
    };
    vi.stubGlobal("localStorage", { getItem: refuse, setItem: refuse, removeItem: refuse, clear: () => undefined });
    setTheme("dark");
    expect(root.dataset.theme).toBe("dark");
  });

  it("is chosen in Settings, where System is the default", async () => {
    signedIn();
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("tab", { name: "Appearance" }));
    const themes = screen.getByRole("radiogroup", { name: "Theme" });
    // Only icons are drawn, in this order: the names are for hovering and for screen readers.
    const names = ["Light", "Dark", "System"];
    expect(within(themes).getAllByRole("radio")).toHaveLength(3);
    within(themes)
      .getAllByRole("radio")
      .forEach((radio, i) => {
        expect(radio).toHaveAccessibleName(names[i]);
      });
    for (const name of names) expect(within(themes).getByTitle(name)).toBeVisible();
    expect(themes).toHaveTextContent(/^$/);
    expect(within(themes).getByRole("radio", { name: "System" })).toBeChecked();
    await userEvent.click(within(themes).getByRole("radio", { name: "Dark" }));
    expect(within(themes).getByRole("radio", { name: "Dark" })).toBeChecked();
    expect(root.dataset.theme).toBe("dark");
  });

  it("is chosen in the account menu too, and Settings says the same", async () => {
    signedIn();
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("tab", { name: "Appearance" }));
    await userEvent.click(screen.getByRole("button", { name: /signed in as yasser/ }));
    expect(await screen.findByRole("menuitemradio", { name: "System" })).toBeChecked();
    for (const name of ["Light", "Dark", "System"]) {
      const item = screen.getByRole("menuitemradio", { name });
      expect(item).toHaveAttribute("title", name);
      expect(item).toHaveTextContent(/^$/);
    }
    await userEvent.click(screen.getByRole("menuitemradio", { name: "Light" }));
    expect(root.dataset.theme).toBe("light");
    // The menu stays open, to try another theme; the page behind it is out of reach until it is closed.
    expect(screen.getByRole("menuitemradio", { name: "Light" })).toBeChecked();
    await userEvent.keyboard("{Escape}");
    expect(await screen.findByRole("radio", { name: "Light" })).toBeChecked();
  });

  it("is reached with the left and right arrows in the account menu, where the icons are side by side", async () => {
    signedIn();
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("button", { name: /signed in as yasser/ }));
    const light = await screen.findByRole("menuitemradio", { name: "Light" });
    const dark = screen.getByRole("menuitemradio", { name: "Dark" });
    light.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(dark).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(root.dataset.theme).toBe("dark");
    await userEvent.keyboard("{ArrowLeft}");
    expect(light).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}"); // Nothing before the first one.
    expect(light).toHaveFocus();
  });
});
