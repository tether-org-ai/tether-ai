import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { READ_ONLY } from "../components/extensions/read-only";
import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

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
        c1: { state: "same", key: "k-deploy-1", detail: { description: "Ship a build." } },
        c2: { state: "same", key: "k-deploy-2", detail: {} },
        c3: { state: "absent", key: null, detail: {} },
      },
    },
    {
      name: "review",
      cells: {
        c1: { state: "differs", key: "k-review-1", detail: { description: "Reviews a change before it merges." } },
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
  plugin: null as string | null,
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

function server(routes: Record<string, (request: Request) => Response | Promise<Response>> = {}) {
  const asked: string[] = [];
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "/api/sync": () => json({ places: [], groups: [] }),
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
  it("shows every state as a mark and a word, a missing skill as a disabled Add", async () => {
    server();
    renderApp("/skills");
    const table = await screen.findByRole("table");
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(["Skill", "Claude · global", "Codex · global", "Cursor · global"]);
    const deploy = within(within(table).getByRole("row", { name: /^deploy/ }));
    expect(deploy.getAllByText("Installed")).toHaveLength(2);
    const add = deploy.getByRole("button", { name: "Add deploy to Cursor · global" });
    expect(add).toBeDisabled();
    expect(add).toHaveAttribute("title", READ_ONLY);
    const review = within(within(table).getByRole("row", { name: /^review/ }));
    expect(review.getByText("Differs")).toBeInTheDocument();
  });

  it("writes each skill's description under its name", async () => {
    server();
    renderApp("/skills");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Ship a build.")).toBeInTheDocument();
  });

  it("keeps a long description to two lines and gives all of it on hover, so a row stays compact", async () => {
    server();
    renderApp("/skills");
    const description = await screen.findByText("Ship a build.");
    expect(description).toHaveClass("line-clamp-2");
    expect(description).toHaveAttribute("title", "Ship a build.");
  });

  it("offers no Add in a column of plugins, which only the plugins can fill", async () => {
    const plugins = { ...column("c4", "Claude · plugins · Ann", "/home/me/.claude/plugins/synced/x"), scope: "plugin" };
    const rows = [{ name: "deploy", cells: { c1: MATRIX.rows[0]?.cells.c1, c4: { state: "absent", detail: {} } } }];
    server({ "/api/skills": () => json({ columns: [MATRIX.columns[0], plugins], rows }) });
    renderApp("/skills");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Not installed")).toBeInTheDocument();
    expect(within(table).queryByRole("button")).not.toBeInTheDocument();
  });

  it("is flagged as a read-only beta", async () => {
    server();
    renderApp("/skills");
    const heading = await screen.findByRole("heading", { level: 1, name: "Skills" });
    expect(heading.parentElement).toHaveTextContent("SkillsBetaRead-only for now");
  });

  it("explains the three marks in a legend", async () => {
    server();
    renderApp("/skills");
    const legend = await screen.findByRole("list", { name: "What the marks mean" });
    expect(
      within(legend)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Installed, same as the others", "Installed, contents differ", "Not installed"]);
  });

  it("counts the skills and places in the subtitle, and says how many have copies that differ", async () => {
    server();
    renderApp("/skills");
    expect(await screen.findByText("2 skills in 3 places. 1 has copies that differ.")).toBeInTheDocument();
  });

  it("has the buttons of the design, disabled with a tip", async () => {
    server();
    renderApp("/skills");
    for (const name of ["Show project skills", "Copy skills"]) {
      const button = await screen.findByRole("button", { name });
      expect(button).toBeDisabled();
      expect(button).toHaveAttribute("title", READ_ONLY);
    }
  });

  it("links a cell that has the skill to its detail in that place, and not an absent one", async () => {
    server();
    renderApp("/skills");
    const table = await screen.findByRole("table");
    const link = within(table).getByRole("link", { name: "review, Claude · global: Differs" });
    expect(link.getAttribute("href")).toBe("/skills/review?place=c1");
    expect(within(table).queryByRole("link", { name: /deploy, Cursor/ })).not.toBeInTheDocument();
    expect(within(table).getByRole("link", { name: "review" })).toHaveAttribute("href", "/skills/review?place=c1");
  });

  it("shows no panel beside the matrix until a skill is picked", async () => {
    server();
    renderApp("/skills");
    await screen.findByRole("table");
    expect(screen.queryByRole("complementary", { name: "Selected skill" })).not.toBeInTheDocument();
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
    expect(within(nav).getByRole("link", { name: "Skills Beta" })).toHaveAttribute("aria-current", "page");
  });
});

describe("the page of a skill", () => {
  it("opens from the matrix as a page of its own, without the matrix", async () => {
    server();
    const { router } = renderApp("/skills");
    const table = await screen.findByRole("table");
    await userEvent.click(within(table).getByRole("link", { name: "review" }));
    expect(await screen.findByRole("heading", { level: 1, name: "review" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/skills/review");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Skills" })).not.toBeInTheDocument();
    router.history.back();
    expect(await screen.findByRole("table")).toBeInTheDocument();
  });

  it("shows its description, folder and files, is flagged as a beta, and links back to the matrix", async () => {
    server();
    renderApp("/skills/review?place=c1");
    const heading = await screen.findByRole("heading", { level: 1, name: "review" });
    expect(heading.parentElement).toHaveTextContent("reviewBetaRead-only for now");
    expect(await screen.findByText("Reviews a change before it merges.")).toBeInTheDocument();
    expect(await screen.findByText("~/.claude/skills/review")).toHaveAttribute(
      "title",
      "/home/me/.claude/skills/review",
    );
    const files = await screen.findByRole("list", { name: "Files" });
    expect(
      within(files)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["SKILL.md", "scripts/check.sh", "ref (link)"]);
    expect(within(screen.getByRole("main")).getByRole("link", { name: "Skills" })).toHaveAttribute("href", "/skills");
  });

  it("warns, in the caution colours, which copy differs from the others", async () => {
    server();
    renderApp("/skills/review?place=c1");
    expect(await screen.findByText("The Claude · global copy differs from the others.")).toBeInTheDocument();
  });

  it("is read-only in the beta: no action works, also when changes are switched on", async () => {
    server({ "/api/system/status": () => json({ ...STATUS, writes_enabled: true }) });
    renderApp("/skills/review?place=c1");
    await screen.findByRole("list", { name: "Files" });
    for (const name of ["Make all copies match Claude · global", "Compare copies", "Copy to…", "Remove"]) {
      const button = screen.getByRole("button", { name });
      expect(button).toBeDisabled();
      expect(button).toHaveAttribute("title", READ_ONLY);
    }
  });

  it("names a place once when its label already has the agent", async () => {
    const columns = MATRIX.columns.map((c, i) => (i === 0 ? { ...c, agent_names: ["Claude"] } : c));
    server({ "/api/skills": () => json({ ...MATRIX, columns }) });
    renderApp("/skills/review?place=c1");
    expect(await screen.findByRole("button", { name: "Make all copies match Claude · global" })).toBeInTheDocument();
    expect(screen.getByText("The Claude · global copy differs from the others.")).toBeInTheDocument();
  });

  it("names the plugin a skill comes from", async () => {
    server({ "/api/skills/k-review-1": () => json({ ...DETAIL, scope: "plugin", plugin: "design" }) });
    renderApp("/skills/review?place=c1");
    expect(await screen.findByText("It comes from the design plugin.")).toBeInTheDocument();
  });

  it("shows the SKILL.md rendered and open, with its front matter apart", async () => {
    server();
    renderApp("/skills/review?place=c1");
    const file = await screen.findByRole("region", { name: "SKILL.md" });
    expect(within(file).getByRole("heading", { name: "Review", level: 1 })).toBeVisible();
    expect(within(file).getByText("diff").tagName).toBe("STRONG");
    expect(within(file).getByText(/description: Reviews a change\./)).toBeVisible();
  });

  it("lists the places it is in, and switches to the copy in another one", async () => {
    const asked = server();
    const { router } = renderApp("/skills/review?place=c1");
    const places = await screen.findByRole("navigation", { name: "Places" });
    expect(
      within(places)
        .getAllByRole("link")
        .map((link) => link.textContent),
    ).toEqual(["Claude · globalDiffers", "Codex · globalInstalled", "Cursor · globalInstalled"]);
    expect(within(places).getByRole("link", { name: /^Claude/ })).toHaveAttribute("aria-current", "page");
    await userEvent.click(within(places).getByRole("link", { name: /^Codex/ }));
    expect(await screen.findByRole("heading", { name: "Codex copy", level: 1 })).toBeInTheDocument();
    expect(within(places).getByRole("link", { name: /^Codex/ })).toHaveAttribute("aria-current", "page");
    expect(within(places).getByRole("link", { name: /^Claude/ })).not.toHaveAttribute("aria-current");
    expect(router.state.location.search).toMatchObject({ place: "c2" });
    expect(asked).toEqual(["k-review-1", "k-review-2"]);
  });

  it("opens the first place when none is given, or the one given is not one of them", async () => {
    server();
    const { router } = renderApp("/skills/review?place=nowhere");
    await screen.findByRole("heading", { level: 1, name: "review" });
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ place: "c1" });
    });
    const bare = renderApp("/skills/review");
    await waitFor(() => {
      expect(bare.router.state.location.search).toMatchObject({ place: "c1" });
    });
  });

  it("says when the skills or this one cannot be read, and tries again", async () => {
    let broken = true;
    server({
      "/api/sync": () => json({ places: [], groups: [] }),
      "/api/skills": () =>
        broken ? json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) : json(MATRIX),
      "/api/skills/k-review-1": () => json({ code: "INTERNAL_ERROR", detail: "The folder is locked." }, 500),
    });
    renderApp("/skills/review?place=c1");
    expect(await screen.findByRole("alert")).toHaveTextContent("The index is busy.");
    broken = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 1, name: "review" })).toBeInTheDocument();
    expect(await screen.findByText("The folder is locked.")).toBeInTheDocument();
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
    expect(await screen.findByText(/not on disk any more/)).toBeInTheDocument();
    expect(screen.getByText("Only the first 1 entries are shown.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "SKILL.md" })).not.toBeInTheDocument();
    expect(screen.getByText("This skill has no SKILL.md.")).toBeInTheDocument();
  });

  it("says when the folder is empty", async () => {
    server({ "/api/skills/k-review-1": () => json({ ...DETAIL, tree: [] }) });
    renderApp("/skills/review?place=c1");
    expect(await screen.findByText("The folder is empty.")).toBeInTheDocument();
  });
});
