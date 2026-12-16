import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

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

function server(status: object = {}, accounts: object[] = [account({})]) {
  const profiles = accounts;
  const patches: unknown[] = [];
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
    "GET /api/accounts": () => json({ accounts: profiles }),
    "PATCH /api/accounts/p-claude": async (request) => {
      const body = (await request.json()) as { label: string | null };
      patches.push(body);
      const first = profiles[0] as { label: string | null };
      first.label = body.label;
      return json(first);
    },
    ...EMPTY_SESSIONS,
  });
  return patches;
}

describe("the welcome screen", () => {
  it("says what was found: the sessions, each agent with its version, and the ones that are not there", async () => {
    server();
    renderApp("/welcome");
    expect(await screen.findByRole("heading", { name: "Welcome to Tether.ai" })).toBeInTheDocument();
    expect(await screen.findByText(/sessions in/)).toHaveTextContent("1,234 sessions in 3 profiles.");
    const agents = within(await screen.findByRole("region", { name: "Agents" }));
    const claude = within(agents.getByRole("heading", { name: "Claude" }).closest("li") as HTMLElement);
    expect(claude.getByText("Found: 2 profiles")).toBeInTheDocument();
    expect(claude.getByText("Tested version")).toBeInTheDocument();
    const codex = within(agents.getByRole("heading", { name: "Codex" }).closest("li") as HTMLElement);
    expect(codex.getByText("Found: 1 profile")).toBeInTheDocument();
    expect(codex.getByText("Newer than tested")).toBeInTheDocument();
    const missing = within(agents.getByRole("heading", { name: "OpenCode" }).closest("li") as HTMLElement);
    expect(missing.getByText("Not found on this machine")).toBeInTheDocument();
    expect(missing.queryByText(/tested/i)).not.toBeInTheDocument();
  });

  it("lets a profile be labelled right there", async () => {
    const patches = server();
    renderApp("/welcome");
    await userEvent.click(await screen.findByRole("button", { name: "Edit the label of /home/me/.claude" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Label" }), "work{Enter}");
    await waitFor(() => {
      expect(patches).toEqual([{ label: "work" }]);
    });
    expect(await screen.findByText("work")).toBeInTheDocument();
  });

  it("lists what needs attention, or says that nothing does", async () => {
    server({
      warnings: [
        { code: "version_untested", message: "Codex 0.177.4 is newer than the versions tested.", agent: "codex" },
      ],
    });
    const first = renderApp("/welcome");
    const section = within(await screen.findByRole("region", { name: "Needs your attention" }));
    expect(await section.findByText("Codex 0.177.4 is newer than the versions tested.")).toBeInTheDocument();
    first.unmount();
    server();
    renderApp("/welcome");
    expect(await screen.findByText(/Nothing. Everything that was found can be read./)).toBeInTheDocument();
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
    expect(await screen.findByText("Reading sessions: 40 so far…")).toBeInTheDocument();
  });

  it("goes on to the sessions", async () => {
    server();
    const { router } = renderApp("/welcome");
    await userEvent.click(await screen.findByRole("link", { name: "Go to your sessions" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
  });

  it("says when there are no profiles, and when the status cannot be read", async () => {
    server({ adapters: [] }, []);
    const empty = renderApp("/welcome");
    expect(await screen.findByText(/No agent profiles were found/)).toBeInTheDocument();
    expect(await screen.findByText(/No agents are set up/)).toBeInTheDocument();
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
});
