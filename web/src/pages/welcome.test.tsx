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
  tested_versions: ["2.1.339"],
  capabilities: ["sessions.read"],
  writable: false,
  takes_sessions: false,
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
  title: "Account1",
  email: null,
  display_name: null,
  org_name: null,
  account_uuid: null,
  org_uuid: null,
  agent_version: "2.1.339",
  writable: false,
  takes_sessions: false,
  sessions: 5,
  ...over,
});

function server(
  status: object = {},
  accounts: Record<string, unknown>[] = [
    account({}),
    account({
      id: "p-codex",
      agent: "codex",
      agent_name: "Codex",
      title: "Account2",
      root: "/home/me/.codex",
      agent_version: "0.177.4",
    }),
  ],
  routes: Record<string, (request: Request) => Response | Promise<Response>> = {},
) {
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () =>
      json({
        ...STATUS,
        adapters: [
          adapter({}),
          adapter({ id: "codex", name: "Codex", version: "0.177.4", profiles: 1 }),
          adapter({ id: "opencode", name: "OpenCode", version: null, profiles: 0 }),
        ],
        index: { ...STATUS.index, sessions: 1234, profiles: 3 },
        ...status,
      }),
    "GET /api/accounts": () => json({ accounts }),
    ...EMPTY_SESSIONS,
    ...routes,
  });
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
      warnings: [{ code: "adapter_failed", message: "The Codex adapter is off.", agent: "codex" }],
    });
    const first = renderApp("/welcome");
    expect((await screen.findByText("The Codex adapter is off.")).closest("[role=status]")).not.toBeNull();
    first.unmount();
    server();
    renderApp("/welcome");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByText(/adapter is off/)).not.toBeInTheDocument();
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

  it("lists each profile with where it is, its account's name, and the e-mail and organization under it", async () => {
    server({}, [
      account({ title: "Work", display_name: "Work", email: "me@work.example", org_name: "Work Org" }),
      account({ id: "p-codex", agent: "codex", agent_name: "Codex", title: "Account1", root: "/home/me/.codex" }),
      account({
        id: "p-desktop",
        kind: "desktop-account",
        title: "Work",
        email: "me@work.example",
        root: "/home/me/.config/Claude/claude-code-sessions/a1",
      }),
    ]);
    renderApp("/welcome");
    expect(await screen.findByRole("heading", { level: 2, name: "Your accounts" })).toBeInTheDocument();
    const cli = within(screen.getByText("Claude CLI in /home/me/.claude").closest("li") as HTMLElement);
    expect(cli.getByText("Work")).toBeInTheDocument();
    expect(cli.getByText("me@work.example · Work Org")).toBeInTheDocument();
    const codex = within(screen.getByText("Codex in /home/me/.codex").closest("li") as HTMLElement);
    expect(codex.getByText("Account1")).toBeInTheDocument();
    expect(codex.getByText("No e-mail or organization on file")).toBeInTheDocument();
    expect(screen.getByText("Claude Desktop account, me@work.example")).toBeInTheDocument();
  });

  it("has nothing to type: no boxes, no label, and no request to the server to name a profile", async () => {
    server();
    renderApp("/welcome");
    await screen.findByRole("heading", { level: 2, name: "Your accounts" });
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByText("Name your profiles")).not.toBeInTheDocument();
  });

  it("opens the sessions with the button", async () => {
    server();
    const { router } = renderApp("/welcome");
    await userEvent.click(await screen.findByRole("button", { name: "Open my sessions" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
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
