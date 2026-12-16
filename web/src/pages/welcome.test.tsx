import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { latestStream } from "../test-event-source";
import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

const adapter = (over: Record<string, unknown>) => ({
  id: "claude",
  name: "Claude",
  version: "2.1.339",
  version_status: "tested",
  tested_versions: ["2.1.339"],
  capabilities: ["sessions.read"],
  writable: false,
  profiles: 2,
  warnings: [],
  ...over,
});

const account = (over: Record<string, unknown>) => ({
  id: "p-claude",
  agent: "claude",
  agent_name: "Claude",
  kind: "config-dir",
  root: "/home/me/.claude",
  label: null as string | null,
  email: null,
  display_name: null,
  account_uuid: null,
  org_uuid: null,
  agent_version: "2.1.339",
  writable: false,
  sessions: 5,
  ...over,
});

function server(
  status: object = {},
  accounts: Record<string, unknown>[] = [
    account({ label: null }),
    account({ id: "p-codex", agent: "codex", agent_name: "Codex", root: "/home/me/.codex", agent_version: "0.177.4" }),
  ],
  routes: Record<string, (request: Request) => Response | Promise<Response>> = {},
) {
  const patches: { id: string; label: string | null }[] = [];
  const patch = (id: string) => async (request: Request) => {
    const body = (await request.json()) as { label: string | null };
    patches.push({ id, label: body.label });
    const mine = accounts.find((candidate) => candidate.id === id) ?? {};
    return json({ ...mine, label: body.label });
  };
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () =>
      json({
        ...STATUS,
        adapters: [
          adapter({}),
          adapter({ id: "codex", name: "Codex", version: "0.177.4", version_status: "newer", profiles: 1 }),
          adapter({ id: "opencode", name: "OpenCode", version: null, version_status: "unknown", profiles: 0 }),
        ],
        index: { ...STATUS.index, sessions: 1234, profiles: 3 },
        ...status,
      }),
    "GET /api/accounts": () => json({ accounts }),
    "PATCH /api/accounts/p-claude": patch("p-claude"),
    "PATCH /api/accounts/p-codex": patch("p-codex"),
    ...EMPTY_SESSIONS,
    ...routes,
  });
  return patches;
}

describe("the welcome screen", () => {
  it("has the whole window: the first-run page, with no navigation rail and no top bar", async () => {
    server();
    renderApp("/welcome");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    expect(screen.queryByRole("search")).not.toBeInTheDocument();
  });

  it("says how many agents and sessions were found on this computer", async () => {
    server();
    renderApp("/welcome");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Found 2 agents and 1,234 sessions on this computer" }),
    ).toBeInTheDocument();
  });

  it("keeps up with the first scan: an index.changed event refreshes the counts it shows", async () => {
    let sessions = 1234;
    server({}, undefined, {
      "/api/system/status": () =>
        json({
          ...STATUS,
          adapters: [adapter({})],
          index: { ...STATUS.index, sessions, profiles: 1 },
        }),
    });
    renderApp("/welcome");
    expect(await screen.findByRole("heading", { level: 1, name: /1,234 sessions/ })).toBeInTheDocument();
    sessions = 2000;
    act(() => {
      latestStream().emit("index.changed");
    });
    expect(await screen.findByRole("heading", { level: 1, name: /2,000 sessions/ })).toBeInTheDocument();
  });

  it("lists each agent found with its folders, version and sessions, and names the ones that are not there", async () => {
    server();
    renderApp("/welcome");
    const agents = within(await screen.findByRole("list", { name: "Agents found" }));
    const claude = within(agents.getByText("Claude").closest("li") as HTMLElement);
    expect(claude.getByText("1 folder, version 2.1.339")).toBeInTheDocument();
    expect(claude.getByText("5")).toBeInTheDocument();
    const codex = within(agents.getByText("Codex").closest("li") as HTMLElement);
    expect(codex.getByText("1 folder, version 0.177.4")).toBeInTheDocument();
    expect(agents.queryByText("OpenCode")).not.toBeInTheDocument();
    expect(screen.getByText("Not found on this computer: OpenCode.")).toBeInTheDocument();
  });

  it("shows what needs attention in a box of its own, and nothing when nothing does", async () => {
    server({
      warnings: [
        { code: "version_untested", message: "Codex 0.177.4 is newer than the versions tested.", agent: "codex" },
      ],
    });
    const first = renderApp("/welcome");
    expect(
      (await screen.findByText("Codex 0.177.4 is newer than the versions tested.")).closest("[role=status]"),
    ).not.toBeNull();
    first.unmount();
    server();
    renderApp("/welcome");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByText(/is newer than the versions tested/)).not.toBeInTheDocument();
  });

  it("says that the first scan is still running", async () => {
    server({
      index: {
        sessions: 40,
        profiles: 1,
        last_full_scan: null,
        scan: { running: true, started_at: null, finished_at: null, sessions_read: 40, failures: 0, error: null },
        watcher: "running",
      },
    });
    renderApp("/welcome");
    expect(await screen.findByRole("heading", { level: 1, name: "Reading sessions: 40 so far" })).toBeInTheDocument();
  });

  it("has one box for each profile, named by where it is, with the label it has", async () => {
    server({}, [
      account({ label: "work" }),
      account({ id: "p-codex", agent: "codex", agent_name: "Codex", root: "/home/me/.codex" }),
      account({
        id: "p-desktop",
        kind: "desktop-account",
        email: "me@work.example",
        root: "/home/me/.config/Claude/claude-code-sessions/a1",
      }),
    ]);
    renderApp("/welcome");
    expect(await screen.findByRole("heading", { level: 2, name: "Name your profiles" })).toBeInTheDocument();
    expect(screen.getByLabelText("Claude CLI in /home/me/.claude")).toHaveValue("work");
    expect(screen.getByLabelText("Codex in /home/me/.codex")).toHaveValue("");
    expect(screen.getByLabelText("Claude Desktop account, me@work.example")).toHaveValue("");
    expect(screen.getByText("You can change names later in Accounts.")).toBeInTheDocument();
  });

  it("saves the two labels that were changed, only those, and opens the sessions", async () => {
    const patches = server();
    const { router } = renderApp("/welcome");
    await userEvent.type(await screen.findByLabelText("Claude in /home/me/.claude"), "work");
    await userEvent.type(screen.getByLabelText("Codex in /home/me/.codex"), "side projects");
    await userEvent.click(screen.getByRole("button", { name: "Open my sessions" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    expect([...patches].sort((a, b) => a.id.localeCompare(b.id))).toEqual([
      { id: "p-claude", label: "work" },
      { id: "p-codex", label: "side projects" },
    ]);
  });

  it("asks nothing of the server when no label was changed, and still opens the sessions", async () => {
    const patches = server();
    const { router } = renderApp("/welcome");
    await userEvent.click(await screen.findByRole("button", { name: "Open my sessions" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    expect(patches).toEqual([]);
  });

  it("removes a label when its box is emptied", async () => {
    const patches = server({}, [account({ label: "old" })]);
    renderApp("/welcome");
    await userEvent.clear(await screen.findByLabelText("Claude in /home/me/.claude"));
    await userEvent.click(screen.getByRole("button", { name: "Open my sessions" }));
    await waitFor(() => {
      expect(patches).toEqual([{ id: "p-claude", label: null }]);
    });
  });

  it("stays open with the error on the field that could not be saved, and does not send the saved one again", async () => {
    const patches = server({}, undefined, {
      "PATCH /api/accounts/p-codex": () =>
        json({ code: "CONFIG_UNWRITABLE", detail: "config.toml cannot be written." }, 500),
    });
    const { router } = renderApp("/welcome");
    await userEvent.type(await screen.findByLabelText("Claude in /home/me/.claude"), "work");
    await userEvent.type(screen.getByLabelText("Codex in /home/me/.codex"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Open my sessions" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("config.toml cannot be written.");
    expect(screen.getByLabelText("Codex in /home/me/.codex")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Codex in /home/me/.codex")).toHaveValue("x");
    expect(router.state.location.pathname).toBe("/welcome");
    expect(patches).toEqual([{ id: "p-claude", label: "work" }]);
  });

  it("says when there are no profiles, and when the status cannot be read", async () => {
    server({ adapters: [] }, []);
    const empty = renderApp("/welcome");
    expect(await screen.findByText(/No agent profiles were found/)).toBeInTheDocument();
    expect(await screen.findByText(/No agents were found/)).toBeInTheDocument();
    empty.unmount();
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500),
      "GET /api/accounts": () => json({ accounts: [] }),
      ...EMPTY_SESSIONS,
    });
    renderApp("/welcome");
    expect((await screen.findAllByRole("alert"))[0]).toHaveTextContent("The index is busy.");
  });

  it("needs a sign-in, like the screens inside the shell", async () => {
    stubApi({ "/api/auth/status": () => authStatus(false, null) });
    const { router } = renderApp("/welcome");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/login");
    });
  });
});
