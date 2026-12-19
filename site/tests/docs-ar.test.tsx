// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { agents } from "../app/content/agents";
import { agentsAr } from "../app/content/agents-ar";
import { DOCS_AR } from "../app/i18n/docs-ar";
import { DOCS_TRANSLATED } from "../app/i18n/locale";
import { arabicPages, docsNav, page, pages, prevNext } from "../app/site-map";

afterEach(cleanup);
const app = (file: string) => resolve(import.meta.dirname, "../app", file);

describe("the Arabic docs", () => {
  it("have a title, a description and a page file for each translated page, and nothing else", () => {
    for (const id of DOCS_TRANSLATED) {
      expect(DOCS_AR[id], id).toBeTruthy();
      expect(existsSync(app(arabicPages.find((p) => p.id === `${id}-ar`)!.file)), id).toBe(true);
      expect(page(id).section, id).not.toBe("site");
    }
    // The contributing pages are for people who write code, and stay in English.
    expect(DOCS_TRANSLATED.filter((id) => page(id).section === "contributing")).toEqual([]);
    for (const [id, text] of Object.entries(DOCS_AR)) {
      expect(pages.some((p) => p.id === id), id).toBe(true);
      expect(text.title + text.description, id).toMatch(/[؀-ۿ]/);
    }
  });

  it("have an Arabic page file that asks for its own page in Arabic, with the same sections as the English one", () => {
    const ids = (source: string) => [...source.matchAll(/<Section\s+id="([^"]+)"/g)].map((m) => m[1]);
    for (const id of DOCS_TRANSLATED) {
      const english = page(id).file;
      if (english.endsWith("agents/agent.tsx")) continue;
      const arabic = arabicPages.find((p) => p.id === `${id}-ar`)!.file;
      const [en, ar] = [readFileSync(app(english), "utf8"), readFileSync(app(arabic), "utf8")];
      expect(ar, id).toContain(`"ar"`);
      // Anchors are the same in both languages, so a link to #section works in each.
      expect(ids(ar), id).toEqual(ids(en));
    }
  });

  it("give the sidebar Arabic titles and addresses, and English ones for the pages that stay English", () => {
    const nav = docsNav("ar");
    expect(nav.map((g) => g.title)).toEqual(["البدء", "الأدلة", "الوكلاء", "المفاهيم", "المرجع", "المساهمة (بالإنجليزية)"]);
    const all = nav.flatMap((g) => g.pages);
    const install = all.find((p) => p.id === "install")!;
    expect([install.title, install.to, install.lang]).toEqual(["التثبيت", "/ar/docs/install/", "ar"]);
    const contributing = all.find((p) => p.id === "contributing")!;
    expect([contributing.title, contributing.to, contributing.lang]).toEqual(["Contributing", "/docs/contributing/", "en"]);
  });

  it("step from one Arabic page to the next Arabic page, skipping the pages that are English", () => {
    const arabic = docsNav("ar").flatMap((g) => g.pages).filter((p) => p.lang === "ar");
    arabic.forEach((p, i) => {
      const { prev, next } = prevNext(p.id, "ar");
      expect(prev?.id, p.id).toBe(arabic[i - 1]?.id);
      expect(next?.id, p.id).toBe(arabic[i + 1]?.id);
    });
  });

  it("have the sentences of every agent, so the Arabic agent pages and table have no English sentence", () => {
    expect(Object.keys(agentsAr).sort()).toEqual(agents.map((a) => a.slug).sort());
    for (const agent of agents) {
      const text = agentsAr[agent.slug]!;
      expect(text.reads.length, agent.slug).toBe(agent.reads.length);
      expect(text.neverOpens.length, agent.slug).toBe(agent.neverOpens.length);
      expect(text.limits.length, agent.slug).toBe(agent.limits.length);
      expect(text.changes.length, agent.slug).toBe(agent.changes.length);
    }
  });
});

describe("an Arabic docs page", () => {
  it("shows its Arabic title, sidebar, 'on this page' and previous and next, right to left", async () => {
    const [{ default: Layout }, { default: Install }] = await Promise.all([
      import("../app/routes/docs/layout"),
      import("../app/routes/docs-ar/install"),
    ]);
    const router = createMemoryRouter(
      [{ path: "/ar/docs/install/", element: <Layout />, children: [{ index: true, element: <Install /> }] }],
      { initialEntries: ["/ar/docs/install/"] },
    );
    render(<RouterProvider router={router} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("التثبيت");
    const sidebar = screen.getAllByRole("navigation", { name: "التوثيق" })[0]!;
    expect(within(sidebar).getByRole("link", { name: "التشغيل الأول" }).getAttribute("href")).toBe("/ar/docs/first-run/");
    expect(within(sidebar).getByRole("link", { name: "التثبيت" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("navigation", { name: "في هذه الصفحة" })).toBeTruthy();
    const nav = screen.getByRole("navigation", { name: "السابق والتالي" });
    expect(within(nav).getByRole("link", { name: /التشغيل الأول/ }).getAttribute("href")).toBe("/ar/docs/first-run/");
    expect(screen.getByRole("link", { name: "عدّل هذه الصفحة على GitHub" }).getAttribute("href")).toContain("routes/docs-ar/install.tsx");
    // Commands stay left to right and in English.
    for (const code of document.querySelectorAll(".code-block")) expect((code as HTMLElement).dir).toBe("ltr");
    expect(screen.getAllByRole("button", { name: "انسخ" }).length).toBeGreaterThan(0);
  });
});
