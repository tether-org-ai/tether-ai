// @vitest-environment jsdom
// Skills and MCP servers are a read-only beta in the app: the site says so, and promises no change on those screens.
import { cleanup, render, screen, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { createMemoryRouter, MemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it } from "vitest";
import { agents } from "../app/content/agents";
import { agentsAr } from "../app/content/agents-ar";
import Home from "../app/routes/home";
import DocsLayout from "../app/routes/docs/layout";
import Mcp from "../app/routes/docs/guides/mcp-servers";
import Skills from "../app/routes/docs/guides/skills";
import McpAr from "../app/routes/docs-ar/guides/mcp-servers";
import SkillsAr from "../app/routes/docs-ar/guides/skills";

afterEach(cleanup);
const source = (file: string) => readFileSync(resolve(import.meta.dirname, "../app", file), "utf8");

describe.each([
  ["English", "/tether-ai/", "Beta", /Read-only for now/, "beta"],
  ["Arabic", "/tether-ai/ar/", "تجريبي", /للقراءة فقط/, "تجريبي"],
] as const)("the %s home page", (_, path, label, readOnly, inText) => {
  const show = () =>
    render(
      <MemoryRouter basename="/tether-ai/" initialEntries={[path]}>
        <Home />
      </MemoryRouter>,
    ).container;

  it("labels the skills and MCP station, and no other", () => {
    const labelled = [...show().querySelectorAll<HTMLElement>("[data-station]")].filter((s) => within(s).queryByText(label));
    expect(labelled.map((s) => s.dataset.station)).toEqual(["sync"]);
    expect(within(labelled[0]!).getByRole("heading", { level: 3 }).textContent).toContain(label);
    expect(within(labelled[0]!).getByText(readOnly)).toBeTruthy();
  });

  it("puts no label in the title, and says it in the text below", () => {
    const words = [...show().querySelectorAll<HTMLElement>("[data-word]")];
    expect(words.map((w) => w.dataset.word)).toEqual(["sessions", "MCPs", "Skills"]);
    expect(words.filter((w) => within(w).queryByText(label))).toEqual([]);
    expect(document.querySelector("[data-hero-text]")!.textContent).toContain(inText);
  });
});

describe.each([
  ["/docs/guides/skills/", Skills, "Beta", "On this page", "Docs"],
  ["/docs/guides/mcp-servers/", Mcp, "Beta", "On this page", "Docs"],
  ["/ar/docs/guides/skills/", SkillsAr, "تجريبي", "في هذه الصفحة", "التوثيق"],
  ["/ar/docs/guides/mcp-servers/", McpAr, "تجريبي", "في هذه الصفحة", "التوثيق"],
] as const)("the guide %s", (path, Page, label, _toc, nav) => {
  it("is labelled in its title and in the sidebar, and says that the screen is read-only", () => {
    const router = createMemoryRouter([{ path, element: <DocsLayout />, children: [{ index: true, element: <Page /> }] }], { initialEntries: [path] });
    render(<RouterProvider router={router} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(label);
    const sidebar = screen.getAllByRole("navigation", { name: nav })[0]!;
    const labelled = within(sidebar).getAllByRole("link").filter((a) => within(a).queryByText(label));
    expect(labelled.map((a) => a.getAttribute("href")!.split("/").at(-2))).toEqual(["skills", "mcp-servers"]);
    expect(screen.getByText(label === "Beta" ? /read-only for now/ : /للقراءة فقط/)).toBeTruthy();
  });
});

describe("what the site says about skills and MCP servers", () => {
  it("is that each agent's are changed from the terminal", () => {
    for (const agent of agents) {
      expect(agent.changes.filter((c) => /skills/.test(c)), agent.slug).toEqual(["Copy and delete skills and MCP servers, from the terminal (beta)"]);
      expect(agentsAr[agent.slug]!.changes.filter((c) => /MCP/.test(c)).every((c) => c.includes("الطرفية") && c.includes("تجريبي")), agent.slug).toBe(true);
    }
  });

  it("names only commands that the app has", () => {
    const files = ["guides/skills", "guides/mcp-servers", "reference/cli"].flatMap((f) => [`routes/docs/${f}.tsx`, `routes/docs-ar/${f}.tsx`]);
    for (const file of files) expect(source(file), file).not.toMatch(/tether skills sync|tether mcp check|\|sync|\|check|<Code>check/);
  });
});
