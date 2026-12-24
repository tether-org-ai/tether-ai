// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { agents } from "../app/content/agents";
import { INSTALL } from "../app/content/install";
import { stations } from "../app/content/stations";
import { MESSAGES, useRememberedLanguage } from "../app/i18n";
import { dirOf, englishPath, LANG_KEY, localeOfPath, localizedPath, TRANSLATED, twinPath } from "../app/i18n/locale";
import { pageMeta } from "../app/meta";
import Home from "../app/routes/home";
import Privacy from "../app/routes/privacy";
import { arabicPages, idOfPath, page, pages } from "../app/site-map";
import { existsSync } from "node:fs";
import { resolve } from "node:path";

afterEach(cleanup);
const { en, ar } = MESSAGES;

describe("language of a path", () => {
  it("reads the language from the router path or the full path", () => {
    expect(localeOfPath("/")).toBe("en");
    expect(localeOfPath("/ar/")).toBe("ar");
    expect(localeOfPath("/tether-ai/ar/privacy/")).toBe("ar");
    expect(localeOfPath("/docs/agents/claude/")).toBe("en");
    expect(localeOfPath("/privacy/")).toBe("en");
    // "ar" is a language only as the first part of the path (after the site base), never deeper in it.
    expect(localeOfPath("/docs/ar/")).toBe("en");
    expect(localeOfPath("/tether-ai/docs/ar/privacy/")).toBe("en");
    expect(localeOfPath("/archive/")).toBe("en");
    expect(dirOf("ar")).toBe("rtl");
    expect(dirOf("en")).toBe("ltr");
  });

  it("finds the twin of a page, and sends an English-only page to the Arabic home page", () => {
    expect(englishPath("/ar/")).toBe("/");
    expect(englishPath("/ar/privacy/")).toBe("/privacy/");
    expect(englishPath("/docs/")).toBe("/docs/");
    expect(twinPath("/", "ar", idOfPath)).toBe("/ar/");
    expect(twinPath("/privacy/", "ar", idOfPath)).toBe("/ar/privacy/");
    expect(twinPath("/docs/contributing/", "ar", idOfPath)).toBe("/ar/");
    expect(twinPath("/ar/privacy/", "en", idOfPath)).toBe("/privacy/");
    expect(twinPath("/tether-ai/ar/", "en", idOfPath)).toBe("/");
  });

  it("never builds an address that leaves the site, whatever the path in the address bar", () => {
    for (const path of ["/ar//evil.com", "/tether-ai/ar//evil.com/x", "/ar///evil.com", "/ar/\\evil.com", "//evil.com", "/ar/nope/"]) {
      for (const to of ["en", "ar"] as const) {
        const target = twinPath(path, to, idOfPath);
        expect(target, `${to} from ${path}`).toMatch(/^\/(?![/\\])/);
        expect(target).not.toContain("evil");
      }
    }
    expect(twinPath("/ar/nope/", "en", idOfPath)).toBe("/");
    expect(localizedPath("/privacy/", "privacy", "ar")).toBe("/ar/privacy/");
    expect(localizedPath("/docs/contributing/", "contributing", "ar")).toBe("/docs/contributing/");
  });

  it("has an Arabic route for each translated page, built from the page file that exists", () => {
    expect(arabicPages.map((p) => p.path).sort()).toEqual(TRANSLATED.map((id) => `/ar${page(id).path}`).sort());
    for (const p of arabicPages) expect(existsSync(resolve(import.meta.dirname, "../app", p.file)), p.file).toBe(true);
    expect(pages.some((p) => p.path.startsWith("/ar"))).toBe(false);
  });
});

/** Every string in a messages object, with the path to it. */
function strings(value: unknown, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") return [[path, "<function>"]];
  if (value && typeof value === "object") return Object.entries(value).flatMap(([k, v]) => strings(v, `${path}.${k}`));
  return [];
}

describe("the messages", () => {
  it("have the same lines in English and in Arabic, none of them empty", () => {
    const english = strings(en).filter(([path]) => !/\.(titles|notes)\./.test(path));
    const arabic = strings(ar).filter(([path]) => !/\.(titles|notes)\./.test(path));
    expect(arabic.map(([path]) => path)).toEqual(english.map(([path]) => path));
    for (const [path, text] of arabic) expect(text.trim().length, path).toBeGreaterThan(0);
  });

  it("are in Arabic: every line that has words has Arabic letters", () => {
    const brandOnly = new Set([".header.github", ".language.other"]);
    for (const [path, text] of strings(ar)) {
      if (brandOnly.has(path) || text === "<function>" || /^[A-Za-z0-9.:/ ]*$/.test(text)) continue;
      expect(text, path).toMatch(/[؀-ۿ]/);
    }
  });

  it("translate every step title and note of the install tabs, and nothing else", () => {
    const steps = Object.values(INSTALL).flatMap((systems) => Object.values(systems).flat());
    const titles = new Set(steps.map((s) => s.title));
    const notes = new Set(steps.flatMap((s) => (s.note ? [s.note] : [])));
    expect(new Set(Object.keys(ar.install.titles))).toEqual(titles);
    expect(new Set(Object.keys(ar.install.notes))).toEqual(notes);
  });

  it("have the six stations in Arabic, and the English ones are the station data", () => {
    for (const s of stations) {
      expect(en.stations[s.kind]).toEqual({ title: s.title, body: s.body });
      expect(ar.stations[s.kind].title).toMatch(/[؀-ۿ]/);
    }
  });

  it("keep the .tether file name and the product names in Latin letters", () => {
    expect(ar.stations.share.body).toContain(".tether");
    expect(ar.faq.t3[0]).toContain("T3 Code");
    expect(ar.faq.agents.answer(agents.map((a) => a.name))).toContain("Cursor CLI");
  });
});

describe("the page head", () => {
  const find = (meta: ReturnType<typeof pageMeta>, key: string, value: string) =>
    meta.find((m) => (m as Record<string, unknown>)[key] === value) as Record<string, string> | undefined;

  it("names both languages on a translated page, with its own address and language", () => {
    const meta = pageMeta("privacy", "ar");
    expect(find(meta, "title", "الخصوصية | Tether.ai")).toBeTruthy();
    expect(find(meta, "rel", "canonical")!.href).toBe("https://tether-org-ai.github.io/tether-ai/ar/privacy/");
    const alternates = meta.filter((m) => (m as Record<string, unknown>).rel === "alternate") as Record<string, string>[];
    expect(alternates.map((a) => [a.hrefLang, a.href])).toEqual([
      ["en", "https://tether-org-ai.github.io/tether-ai/privacy/"],
      ["ar", "https://tether-org-ai.github.io/tether-ai/ar/privacy/"],
      ["x-default", "https://tether-org-ai.github.io/tether-ai/privacy/"],
    ]);
    expect(find(meta, "property", "og:locale")!.content).toBe("ar");
  });

  it("leaves a page with no twin as it was, in English", () => {
    const meta = pageMeta("contributing");
    expect(meta.filter((m) => (m as Record<string, unknown>).rel === "alternate")).toHaveLength(0);
    expect(find(meta, "property", "og:locale")!.content).toBe("en");
    expect(find(meta, "title", "Contributing | Tether.ai")).toBeTruthy();
  });
});

describe("the Arabic home page", () => {
  beforeEach(() => {
    render(
      <MemoryRouter basename="/tether-ai/" initialEntries={["/tether-ai/ar/"]}>
        <Home />
      </MemoryRouter>,
    );
  });

  it("has one h1 that reads as a whole Arabic sentence, and the same six stations, in the same order", () => {
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain("إدارة المحادثات وخوادم MCP والمهارات");
    const titles = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent).slice(0, 6);
    expect(titles).toEqual(stations.map((s) => ar.stations[s.kind].title + (s.beta ? ` ${ar.beta}` : "")));
  });

  it("has the same sections as the English page: the not-run message, privacy, landing, install and four questions", () => {
    expect(screen.getByRole("heading", { level: 2, name: ar.notRunning.title })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: ar.privacyBand.title })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: ar.landing.title })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: ar.install.title })).toBeTruthy();
    expect(within(screen.getByRole("region", { name: ar.faq.title })).getAllByRole("group")).toHaveLength(4);
  });

  it("shows no English sentence outside the pictures of the app and the code", () => {
    const leftovers: string[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if ((node.parentElement as HTMLElement).closest("[dir=ltr], .sr-only[lang=en]")) continue;
      const text = node.textContent!.replace(/https?:\/\/\S+/g, "");
      if (/[A-Za-z]+(\s+[A-Za-z]+){2,}/.test(text)) leftovers.push(text.trim());
    }
    expect(leftovers).toEqual([]);
  });

  it("links into the Arabic pages", () => {
    const hrefs = (name: RegExp | string) => screen.getAllByRole("link", { name }).map((a) => a.getAttribute("href"));
    expect(hrefs(ar.hero.docs)).toContain("/tether-ai/ar/docs/");
    expect(hrefs(ar.faq.more)).toEqual(["/tether-ai/ar/docs/reference/faq/"]);
    expect(hrefs(ar.install.license.guide)).toEqual(["/tether-ai/ar/docs/install/"]);
  });

  it("keeps the commands and the pictures of the app left to right", () => {
    expect(document.querySelectorAll("[dir=ltr]").length).toBeGreaterThan(5);
    for (const code of document.querySelectorAll(".code-block")) expect((code as HTMLElement).dir).toBe("ltr");
  });
});

describe("the Arabic privacy page", () => {
  it("has the same five sections, with the same anchors, as the English one", () => {
    const ids = (container: HTMLElement) => [...container.querySelectorAll("h2")].map((h) => h.id);
    const english = render(<MemoryRouter initialEntries={["/privacy/"]}><Privacy /></MemoryRouter>);
    const englishIds = ids(english.container);
    cleanup();
    const arabic = render(<MemoryRouter initialEntries={["/ar/privacy/"]}><Privacy /></MemoryRouter>);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("الخصوصية");
    expect(ids(arabic.container)).toEqual(englishIds);
    expect(englishIds).toHaveLength(5);
  });
});

describe("the remembered language", () => {
  function Where() {
    useRememberedLanguage();
    return <p data-testid="where">{useLocation().pathname}</p>;
  }
  const open = (path: string) =>
    render(
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="*" element={<Where />} />
        </Routes>
      </MemoryRouter>,
    );

  beforeEach(() => localStorage.clear());

  it("takes a visitor who chose Arabic from an English page with a twin to the twin", () => {
    localStorage.setItem(LANG_KEY, "ar");
    open("/privacy/");
    expect(screen.getByTestId("where").textContent).toBe("/ar/privacy/");
  });

  it("leaves English-only pages, Arabic addresses and visitors who chose nothing or English alone", () => {
    localStorage.setItem(LANG_KEY, "ar");
    open("/docs/contributing/");
    expect(screen.getByTestId("where").textContent).toBe("/docs/contributing/");
    cleanup();
    open("/ar/");
    expect(screen.getByTestId("where").textContent).toBe("/ar/");
    cleanup();
    localStorage.setItem(LANG_KEY, "en");
    open("/");
    expect(screen.getByTestId("where").textContent).toBe("/");
    cleanup();
    localStorage.clear();
    open("/");
    expect(screen.getByTestId("where").textContent).toBe("/");
  });
});
