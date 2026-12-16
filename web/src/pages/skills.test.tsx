import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

const column = (id: string, label: string, path: string) => ({
  id,
  label,
  path,
  agents: [],
  agent_names: [],
  profile_ids: [],
  scope: "global",
  project: null,
});

const MATRIX = {
  columns: [
    column("c1", "Claude · global", "/home/me/.claude/skills"),
    column("c2", "Codex · global", "/home/me/.codex/skills"),
    column("c3", "Cursor · global", "/home/me/.cursor/skills"),
  ],
  rows: [
    {
      name: "deploy",
      cells: {
        c1: { state: "same", key: "k-deploy-1", detail: {} },
        c2: { state: "same", key: "k-deploy-2", detail: {} },
        c3: { state: "absent", key: null, detail: {} },
      },
    },
    {
      name: "review",
      cells: {
        c1: { state: "differs", key: "k-review-1", detail: {} },
        c2: { state: "same", key: "k-review-2", detail: {} },
        c3: { state: "same", key: "k-review-3", detail: {} },
      },
    },
  ],
};

const DETAIL = {
  key: "k-review-1",
  name: "review",
  description: "Reviews a change before it merges.",
  agent: "claude",
  agent_name: "Claude",
  profile_id: "p",
  scope: "global",
  project: null,
  path: "/home/me/.claude/skills/review",
  content_hash: "abc",
  exists: true,
  tree: [
    { path: "SKILL.md", kind: "file", size: 2048 },
    { path: "scripts", kind: "dir", size: null },
    { path: "scripts/check.sh", kind: "file", size: 120 },
    { path: "ref", kind: "link", size: null },
  ],
  tree_truncated: false,
  skill_md: "---\nname: review\ndescription: Reviews a change.\n---\n# Review\n\nRead the **diff** first.",
};

function server(routes: Record<string, (request: Request) => Response> = {}) {
  const asked: string[] = [];
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "/api/skills": () => json(MATRIX),
    "/api/skills/k-review-1": () => {
      asked.push("k-review-1");
      return json(DETAIL);
    },
    "/api/skills/k-review-2": () => {
      asked.push("k-review-2");
      return json({ ...DETAIL, key: "k-review-2", agent: "codex", agent_name: "Codex", skill_md: "# Codex copy" });
    },
    ...routes,
  });
  return asked;
}

describe("the skills matrix", () => {
  it("shows every state as an icon and a word, so colour is not the only signal", async () => {
    server();
    renderApp("/skills");
    const table = await screen.findByRole("table");
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual([
      "Name",
      "Claude · global/home/me/.claude/skills",
      "Codex · global/home/me/.codex/skills",
      "Cursor · global/home/me/.cursor/skills",
    ]);
    const deploy = within(within(table).getByRole("row", { name: /^deploy/ }));
    expect(deploy.getAllByText("Same")).toHaveLength(2);
    expect(deploy.getByText("Absent")).toBeInTheDocument();
    const review = within(within(table).getByRole("row", { name: /^review/ }));
    expect(review.getByText("Differs")).toBeInTheDocument();
    for (const row of within(table).getAllByRole("row").slice(1)) {
      // Every cell has an icon (an svg) beside its word.
      for (const cell of within(row).getAllByRole("cell")) expect(cell.querySelector("svg")).not.toBeNull();
    }
  });

  it("explains the three states in a legend", async () => {
    server();
    renderApp("/skills");
    const legend = await screen.findByRole("list", { name: "What the cells mean" });
    expect(within(legend).getAllByRole("listitem")).toHaveLength(3);
    expect(within(legend).getByText(/not the same as in most places/)).toBeInTheDocument();
  });

  it("links a cell that has the skill to its detail in that place, and not an absent one", async () => {
    server();
    renderApp("/skills");
    const table = await screen.findByRole("table");
    const link = within(table).getByRole("link", { name: "review, Claude · global: Differs" });
    expect(link.getAttribute("href")).toBe("/skills/review?place=c1");
    expect(within(table).queryByRole("link", { name: /deploy, Cursor/ })).not.toBeInTheDocument();
  });

  it("filters the names, and says how many are shown", async () => {
    server();
    renderApp("/skills");
    await screen.findByRole("table");
    expect(screen.getByText("2 of 2 skills")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("searchbox", { name: "Filter by name" }), "REV");
    expect(screen.getByText("1 of 2 skills")).toBeInTheDocument();
    expect(screen.queryByRole("rowheader", { name: "deploy" })).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole("searchbox", { name: "Filter by name" }), "zzz");
    expect(screen.getByText("No skills match this name.")).toBeInTheDocument();
  });

  it("says so when there are no skills, and when they cannot be read", async () => {
    server({ "/api/skills": () => json({ columns: [], rows: [] }) });
    const empty = renderApp("/skills");
    expect(await screen.findByText(/No skills were found/)).toBeInTheDocument();
    empty.unmount();
    server({ "/api/skills": () => json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) });
    renderApp("/skills");
    expect(await screen.findByRole("alert")).toHaveTextContent("The index is busy.");
  });

  it("is in the navigation rail", async () => {
    server();
    renderApp("/skills");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Skills" })).toHaveAttribute("aria-current", "page");
  });
});

describe("a skill's detail", () => {
  it("shows the description, the SKILL.md rendered with its front matter apart, and the file tree", async () => {
    server();
    renderApp("/skills/review?place=c1");
    expect(await screen.findByRole("heading", { name: "review" })).toBeInTheDocument();
    expect(await screen.findByText("Reviews a change before it merges.")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Review", level: 1 })).toBeInTheDocument();
    expect(screen.getByText("diff").tagName).toBe("STRONG");
    expect(screen.getByText("Front matter")).toBeInTheDocument();
    expect(screen.getByText(/description: Reviews a change\./)).toBeInTheDocument();
    const files = screen.getByRole("list", { name: "Files" });
    expect(
      within(files)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["SKILL.md2.0 KB", "scripts", "check.sh120 B", "ref(link)"]);
    expect(screen.getByText("/home/me/.claude/skills/review")).toBeInTheDocument();
  });

  it("lists the places that have the skill, with each state, and switches between them", async () => {
    const asked = server();
    const { router } = renderApp("/skills/review?place=c1");
    const places = await screen.findByRole("navigation", { name: "Places with this skill" });
    expect(
      within(places)
        .getAllByRole("link")
        .map((l) => l.textContent),
    ).toEqual(["Claude · globalDiffers", "Codex · globalSame", "Cursor · globalSame"]);
    expect(within(places).getByRole("link", { name: /Claude/ })).toHaveAttribute("aria-current", "page");
    await userEvent.click(within(places).getByRole("link", { name: /Codex/ }));
    expect(await screen.findByRole("heading", { name: "Codex copy", level: 1 })).toBeInTheDocument();
    expect(router.state.location.search).toMatchObject({ place: "c2" });
    expect(asked).toEqual(["k-review-1", "k-review-2"]);
  });

  it("opens the first place when none is given, or the one given is not one of them", async () => {
    server();
    const { router } = renderApp("/skills/review?place=nowhere");
    expect(await screen.findByText("Reviews a change before it merges.")).toBeInTheDocument();
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ place: "c1" });
    });
    const bare = renderApp("/skills/review");
    await waitFor(() => {
      expect(bare.router.state.location.search).toMatchObject({ place: "c1" });
    });
  });

  it("says when there is no skill of that name, and links back", async () => {
    server();
    renderApp("/skills/missing");
    expect(await screen.findByText(/There is no skill with this name/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to skills" })).toHaveAttribute("href", "/skills");
  });

  it("says when the skill has no SKILL.md, or its folder is gone, or its files were cut", async () => {
    server({
      "/api/skills/k-review-1": () =>
        json({
          ...DETAIL,
          skill_md: null,
          exists: false,
          tree: [{ path: "a.txt", kind: "file", size: 1 }],
          tree_truncated: true,
        }),
    });
    renderApp("/skills/review?place=c1");
    expect(await screen.findByText("This skill has no SKILL.md.")).toBeInTheDocument();
    expect(screen.getByText(/not on disk any more/)).toBeInTheDocument();
    expect(screen.getByText("Only the first 1 entries are shown.")).toBeInTheDocument();
  });

  it("says when the folder is empty", async () => {
    server({ "/api/skills/k-review-1": () => json({ ...DETAIL, tree: [] }) });
    renderApp("/skills/review?place=c1");
    expect(await screen.findByText("The folder is empty.")).toBeInTheDocument();
  });

  it("opens a skill from the matrix", async () => {
    server();
    const { router } = renderApp("/skills");
    await userEvent.click(await screen.findByRole("link", { name: "review, Codex · global: Same" }));
    await screen.findByRole("heading", { name: "Codex copy", level: 1 });
    expect(router.state.location.pathname).toBe("/skills/review");
    expect(nth(screen.getAllByRole("heading", { level: 1 }), 0)).toHaveTextContent("review");
  });
});
