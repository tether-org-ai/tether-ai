import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../test-utils";
import { REVEAL_SECONDS } from "./mcp";

afterEach(() => {
  asked.length = 0;
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const CLEAR_TOKEN = "ghp_clearTokenValue0123456789abcdefgh"; // gitleaks:allow
const CLEAR_HEADER = "Bearer clear-header-value-9876"; // gitleaks:allow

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
    column("m1", "Claude · global", "/home/me/.claude.json"),
    column("m2", "Cursor · global", "/home/me/.cursor/mcp.json"),
  ],
  rows: [
    {
      name: "github",
      cells: {
        m1: { state: "same", key: "s-github-1", detail: { transport: "stdio", enabled: true } },
        m2: { state: "differs", key: "s-github-2", detail: { transport: "http", enabled: false } },
      },
    },
    {
      name: "files",
      cells: {
        m1: { state: "same", key: "s-files", detail: { transport: "stdio", enabled: true } },
        m2: { state: "absent", detail: {} },
      },
    },
  ],
};

const SERVER = {
  key: "s-github-1",
  name: "github",
  agent: "claude",
  agent_name: "Claude",
  profile_id: "p",
  scope: "global",
  project: null,
  source: "/home/me/.claude.json",
  transport: "stdio",
  enabled: true,
  command: "npx",
  args: ["-y", "@mcp/github", "--token", "••••wxyz"],
  url: "https://api.example.com/mcp?key=••••9f2a",
  env: { GITHUB_TOKEN: "••••efgh", REGION: "eu" },
  headers: { Authorization: "••••9876" },
  extra_keys: ["timeout"],
  plugin: null as string | null,
};

const PLUGIN_NAME = "plugin:design:figma";
const PLUGIN_MATRIX = {
  columns: [
    { ...nth(MATRIX.columns, 0), label: "Claude · user", scope: "user", profile_ids: ["p"], agents: ["claude"] },
    {
      ...column("m3", "Claude · plugins · Ann", "/home/me/.claude/plugins/synced/x"),
      scope: "plugin",
      profile_ids: ["p"],
      agents: ["claude"],
      agent_names: ["Claude"],
    },
  ],
  rows: [
    {
      name: PLUGIN_NAME,
      cells: {
        m1: { state: "absent", detail: {} },
        m3: { state: "same", key: "s-figma", detail: { transport: "http", enabled: true, plugin: "design" } },
      },
    },
  ],
};
const PLUGIN_ROUTES = {
  "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
  "/api/mcp": () => json(PLUGIN_MATRIX),
  "/api/mcp/s-figma": () =>
    json({ ...SERVER, key: "s-figma", name: PLUGIN_NAME, scope: "plugin", transport: "http", plugin: "design" }),
};

function server(routes: Record<string, (request: Request) => Response | Promise<Response>> = {}) {
  return stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "/api/mcp": () => json(MATRIX),
    "/api/mcp/s-github-1": () => json(SERVER),
    "/api/mcp/s-github-2": () =>
      json({ ...SERVER, key: "s-github-2", agent: "cursor", agent_name: "Cursor", transport: "http" }),
    "POST /api/mcp/reveal": async (request) => {
      const body = (await request.json()) as { key: string; field: string; name: string };
      asked.push(body);
      if (body.field === "env") return json({ value: CLEAR_TOKEN });
      if (body.field === "headers") return json({ value: CLEAR_HEADER });
      return json({ value: `clear-${body.field}-${body.name}` });
    },
    ...routes,
  });
}

/** What was sent to the reveal route, in order. */
const asked: unknown[] = [];

describe("the MCP matrix", () => {
  it("shows each server by place with the design's words, and where it runs under its name", async () => {
    server();
    renderApp("/mcp");
    const table = await screen.findByRole("table");
    const github = within(within(table).getByRole("row", { name: /github/ }));
    expect(github.getByText("Set up")).toBeInTheDocument();
    expect(github.getByText("Different settings")).toBeInTheDocument();
    expect(github.getByText("Runs on this computer")).toBeInTheDocument();
    expect(within(table).getByText("Not set up")).toBeInTheDocument();
    expect(github.getByRole("link", { name: "github, Cursor · global: Different settings" })).toHaveAttribute(
      "href",
      "/mcp/github?place=m2",
    );
  });

  it("has the select column and the Add server button of the design, disabled until release 2", async () => {
    server();
    renderApp("/mcp");
    const table = await screen.findByRole("table");
    const box = within(table).getByRole("checkbox", { name: "Select github" });
    expect(box).toBeDisabled();
    expect(box).toHaveAttribute("title", "Comes in release 2");
    expect(screen.getByRole("button", { name: "Add server" })).toBeDisabled();
  });

  it("counts the servers and agents in the subtitle", async () => {
    server();
    renderApp("/mcp");
    expect(await screen.findByText(/^2 servers configured across 0 agents\./)).toBeInTheDocument();
  });

  it("says whose plugins a column has, and which plugin a server comes from", async () => {
    server(PLUGIN_ROUTES);
    renderApp("/mcp");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Claude · plugins · Ann")).toBeInTheDocument();
    expect(within(table).getByText("Remote, over HTTP · design plugin")).toBeInTheDocument();
  });

  it("shows a plugin's server view-only, with a copy to the agent's own servers", async () => {
    server(PLUGIN_ROUTES);
    renderApp(`/mcp/${PLUGIN_NAME}?place=m3`);
    expect(await screen.findByText(/it comes from the design plugin/)).toBeInTheDocument();
    for (const name of ["Edit", "Switch off", "Delete"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
    const copy = screen.getByRole("button", { name: "Copy to…" });
    await waitFor(() => {
      expect(copy).toBeEnabled();
    });
    await userEvent.click(copy);
    const choose = await screen.findByRole("dialog", { name: `Copy ${PLUGIN_NAME}` });
    expect(within(choose).getAllByRole("checkbox")).toHaveLength(1);
    expect(within(choose).getByRole("checkbox", { name: "Claude · user" })).toBeInTheDocument();
  });

  it("says when there are none, and when they cannot be read", async () => {
    server({ "/api/mcp": () => json({ columns: [], rows: [] }) });
    const empty = renderApp("/mcp");
    expect(await screen.findByText(/No MCP servers were found/)).toBeInTheDocument();
    empty.unmount();
    server({ "/api/mcp": () => json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) });
    renderApp("/mcp");
    expect(await screen.findByRole("alert")).toHaveTextContent("The index is busy.");
  });

  it("is in the navigation rail", async () => {
    server();
    renderApp("/mcp");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "MCP servers" })).toHaveAttribute("aria-current", "page");
  });
});

describe("a server picked in the matrix", () => {
  it("selects its row and names it in the panel beside the matrix", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    const aside = await screen.findByRole("complementary", { name: "Selected server" });
    expect(within(aside).getByRole("heading", { level: 2, name: "github" })).toBeInTheDocument();
    expect(await within(aside).findByText("GITHUB_TOKEN")).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByRole("row", { name: /github/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("goes back to the matrix with the close button, and with Escape", async () => {
    server();
    const { router } = renderApp("/mcp/github?place=m1");
    const aside = await screen.findByRole("complementary", { name: "Selected server" });
    await userEvent.click(within(aside).getByRole("button", { name: "Close" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/mcp");
    });
    await router.navigate({ to: "/mcp/$name", params: { name: "github" }, search: { place: "m1" } });
    await screen.findByRole("complementary", { name: "Selected server" });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/mcp");
    });
  });
});

describe("an MCP server's settings", () => {
  it("shows the form with every secret masked, and holds no clear value until one is asked for", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    await screen.findByText("GITHUB_TOKEN");
    expect(screen.getByText("npx")).toBeInTheDocument();
    expect(screen.getByText("••••efgh")).toBeInTheDocument();
    expect(screen.getByText("••••9876")).toBeInTheDocument();
    expect(screen.getByText("eu")).toBeInTheDocument(); // not a secret: shown as it is
    expect(screen.getByText(/Kept as they are: timeout/)).toBeInTheDocument();
    const text = document.body.textContent;
    for (const clear of [CLEAR_TOKEN, CLEAR_HEADER, "clear-"]) expect(text).not.toContain(clear);
    expect(asked).toEqual([]);
  });

  it("shows one secret in clear when asked, from the field and name that it is, and hides it again", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    expect(await screen.findByText(CLEAR_TOKEN)).toBeInTheDocument();
    expect(screen.queryByText("••••efgh")).not.toBeInTheDocument();
    expect(asked).toEqual([{ key: "s-github-1", field: "env", name: "GITHUB_TOKEN" }]);
    await userEvent.click(screen.getByRole("button", { name: "Hide GITHUB_TOKEN" }));
    expect(screen.getByText("••••efgh")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain(CLEAR_TOKEN);
  });

  it("asks for an argument by its position and the URL by itself", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal argument 4" }));
    expect(await screen.findByText("clear-args-3")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reveal the URL" }));
    expect(await screen.findByText("clear-url-")).toBeInTheDocument();
  });

  it("shows only one at a time: asking for another hides the first", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    await screen.findByText(CLEAR_TOKEN);
    await userEvent.click(screen.getByRole("button", { name: "Reveal Authorization" }));
    expect(await screen.findByText(CLEAR_HEADER)).toBeInTheDocument();
    expect(document.body.textContent).not.toContain(CLEAR_TOKEN);
    expect(screen.getByRole("button", { name: "Reveal GITHUB_TOKEN" })).toBeInTheDocument();
  });

  it("hides the value by itself after a while", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server();
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    await screen.findByText(CLEAR_TOKEN);
    act(() => {
      vi.advanceTimersByTime((REVEAL_SECONDS - 1) * 1_000);
    });
    expect(screen.getByText(CLEAR_TOKEN)).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(2_000);
    });
    expect(screen.queryByText(CLEAR_TOKEN)).not.toBeInTheDocument();
    expect(screen.getByText("••••efgh")).toBeInTheDocument();
  });

  it("hides the value when the page goes to the background", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    await screen.findByText(CLEAR_TOKEN);
    vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(screen.queryByText(CLEAR_TOKEN)).not.toBeInTheDocument();
    vi.restoreAllMocks();
  });

  it("hides the value when the other view is chosen, and the JSON never holds a clear value", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    await screen.findByText(CLEAR_TOKEN);
    await userEvent.click(screen.getByRole("tab", { name: "JSON" }));
    const view = screen.getByLabelText("The server as JSON, with secrets masked");
    expect(JSON.parse(view.textContent)).toMatchObject({
      command: "npx",
      env: { GITHUB_TOKEN: "••••efgh", REGION: "eu" },
      headers: { Authorization: "••••9876" },
    });
    expect(document.body.textContent).not.toContain(CLEAR_TOKEN);
    await userEvent.click(screen.getByRole("tab", { name: "Form" }));
    expect(screen.getByText("••••efgh")).toBeInTheDocument();
  });

  it("keeps the value masked and says why when it cannot be read", async () => {
    server({
      "POST /api/mcp/reveal": () =>
        json({ code: "NOT_FOUND", detail: "The server is no longer in its config file." }, 404),
    });
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    expect(await screen.findByText("The server is no longer in its config file.")).toBeInTheDocument();
    expect(screen.getByText("••••efgh")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reveal GITHUB_TOKEN" })).toBeEnabled();
  });

  it("drops a value that arrives after it was hidden", async () => {
    let release: (response: Response) => void = () => undefined;
    server({ "POST /api/mcp/reveal": () => new Promise<Response>((resolve) => (release = resolve)) });
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    await userEvent.click(screen.getByRole("tab", { name: "JSON" })); // hides, and so forgets what was asked
    release(json({ value: CLEAR_TOKEN }));
    await userEvent.click(screen.getByRole("tab", { name: "Form" }));
    await waitFor(() => {
      expect(screen.getByText("••••efgh")).toBeInTheDocument();
    });
    expect(document.body.textContent).not.toContain(CLEAR_TOKEN);
  });

  it("forgets a shown value when another place is chosen", async () => {
    server();
    const { router } = renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Reveal GITHUB_TOKEN" }));
    await screen.findByText(CLEAR_TOKEN);
    await userEvent.click(screen.getByRole("link", { name: "github, Cursor · global: Different settings" }));
    await screen.findByText("http");
    expect(router.state.location.search).toMatchObject({ place: "m2" });
    expect(document.body.textContent).not.toContain(CLEAR_TOKEN);
    expect(nth(screen.getAllByRole("button", { name: "Reveal GITHUB_TOKEN" }), 0)).toBeInTheDocument();
  });

  it("opens the first place when none is given, and says when there is no such server", async () => {
    server();
    const first = renderApp("/mcp/github");
    await waitFor(() => {
      expect(first.router.state.location.search).toMatchObject({ place: "m1" });
    });
    first.unmount();
    renderApp("/mcp/missing");
    expect(await screen.findByText(/There is no MCP server with this name/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to MCP servers" })).toHaveAttribute("href", "/mcp");
  });

  it("has its change buttons off, with the reason, while changes are not switched on", async () => {
    server();
    renderApp("/mcp/github?place=m1");
    const edit = await screen.findByRole("button", { name: "Edit" });
    expect(edit).toBeDisabled();
    expect(edit).toHaveAttribute("title", "Changing servers is not switched on yet");
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
  });

  it("deletes after a preview and offers Undo", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/mcp_delete": async (request) => {
        calls.push(JSON.stringify(await request.json()));
        return json({
          id: "p1",
          kind: "mcp_delete",
          title: "Delete github (Claude)",
          preview: [{ path: "/home/me/.claude.json", change: "change", summary: "Delete github", diff: "- gone" }],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
      "POST /api/plans/p1/apply": () => json({ job_id: "j1" }, 202),
      "/api/jobs/j1": () =>
        json({ id: "j1", status: "done", result: { operation_id: "op-1" }, error: null, error_code: null }),
    });
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete github (Claude)" });
    expect(calls).toEqual(['{"keys":["s-github-1"]}']);
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Server deleted")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
  });

  it("copies to the places chosen and shows what was left out", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/mcp_copy": async (request) => {
        calls.push(JSON.stringify(await request.json()));
        return json({
          id: "p2",
          kind: "mcp_copy",
          title: "Copy github",
          preview: [{ path: "/home/me/.cursor/mcp.json", change: "change", summary: "Copy github", diff: null }],
          warnings: ["“remote” is a remote server (http); Codex cannot run it, so it was not copied."],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
    });
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Copy to…" }));
    const choose = await screen.findByRole("dialog", { name: "Copy github" });
    expect(within(choose).getByRole("button", { name: "Preview" })).toBeDisabled();
    await userEvent.click(within(choose).getByRole("checkbox", { name: "Cursor · global" }));
    await userEvent.click(within(choose).getByRole("button", { name: "Preview" }));
    expect(await screen.findByText(/Codex cannot run it/)).toBeInTheDocument();
    expect(JSON.parse(calls[0] ?? "{}") as object).toMatchObject({
      keys: ["s-github-1"],
      targets: [{ scope: "global" }],
    });
  });

  it("edits as JSON and previews", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/mcp_edit": async (request) => {
        calls.push(JSON.stringify(await request.json()));
        return json({
          id: "p3",
          kind: "mcp_edit",
          title: "Edit github in Claude",
          preview: [{ path: "/home/me/.claude.json", change: "change", summary: "Edit", diff: null }],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
    });
    renderApp("/mcp/github?place=m1");
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    const field = await screen.findByRole("textbox", { name: "Settings" });
    expect((field as HTMLTextAreaElement).value).toContain("••••efgh");
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    await screen.findByRole("dialog", { name: "Edit github in Claude" });
    expect(JSON.parse(calls[0] ?? "{}") as object).toMatchObject({ key: "s-github-1", server: { command: "npx" } });
  });
});
