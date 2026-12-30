import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

const profile = (id: string, root: string) => ({
  id,
  agent: "claude",
  agent_name: "Claude",
  kind: "config-dir",
  root,
  title: "Account1",
  email: null,
  display_name: null,
  org_name: null,
  account_uuid: null,
  org_uuid: null,
  agent_version: "2.1.339",
  writable: true,
  takes_sessions: true,
  sessions: 2,
});

const PROFILES = [profile("claude:~/.claude", "~/.claude"), profile("claude:~/.claude-work", "~/.claude-work")];

const PLAN = {
  id: "plan-1",
  kind: "history_share",
  title: "Share one history between 2 Claude Code profiles",
  preview: [{ path: "~/.claude/projects", change: "change", summary: "Moves 1 file", diff: null }],
  warnings: [],
  cautions: [],
  snapshot_bytes: 0,
  created_at: "2026-12-30T10:00:00Z",
  expires_at: "2026-12-30T10:10:00Z",
  next_command: null,
};

function server(
  plan: (body: unknown) => Response = () => json(PLAN),
  { profiles = PROFILES, writes = true } = {},
): unknown[] {
  const asked: unknown[] = [];
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json({ ...STATUS, writes_enabled: writes }),
    ...EMPTY_SESSIONS,
    "GET /api/accounts": () => json({ accounts: profiles }),
    "POST /api/plans/history_share": async (request) => {
      const body: unknown = await request.json();
      asked.push(body);
      return plan(body);
    },
  });
  return asked;
}

async function openGuide() {
  renderApp("/accounts");
  await userEvent.click(await screen.findByRole("button", { name: "Share history" }));
  return screen.findByRole("dialog", { name: "Share one history" });
}

describe("sharing one history between Claude Code profiles", () => {
  it("explains what happens and previews the change for the chosen profiles", async () => {
    const asked = server();
    const guide = await openGuide();

    expect(guide).toHaveTextContent("Close Claude Code");
    expect(within(guide).getByLabelText("~/.claude")).toBeChecked();
    expect(within(guide).getByLabelText("~/.claude-work")).toBeChecked();
    await userEvent.click(within(guide).getByRole("button", { name: "Preview" }));

    expect(await screen.findByRole("dialog", { name: PLAN.title })).toHaveTextContent("Moves 1 file");
    expect(asked).toEqual([{ profiles: ["claude:~/.claude", "claude:~/.claude-work"] }]);
  });

  it("sends the folder that was typed", async () => {
    const asked = server();
    const guide = await openGuide();

    await userEvent.type(within(guide).getByLabelText("Shared folder"), "~/history");
    await userEvent.click(within(guide).getByRole("button", { name: "Preview" }));

    await screen.findByRole("dialog", { name: PLAN.title });
    expect(asked).toEqual([{ profiles: ["claude:~/.claude", "claude:~/.claude-work"], shared: "~/history" }]);
  });

  it("needs two profiles", async () => {
    server();
    const guide = await openGuide();

    await userEvent.click(within(guide).getByLabelText("~/.claude-work"));

    expect(within(guide).getByRole("button", { name: "Preview" })).toBeDisabled();
  });

  it("says why it was refused", async () => {
    server(() => json({ code: "UNSUPPORTED", detail: "Shared history cannot be set up from Docker." }, 422));
    const guide = await openGuide();

    await userEvent.click(within(guide).getByRole("button", { name: "Preview" }));

    expect(await within(guide).findByRole("alert")).toHaveTextContent("cannot be set up from Docker");
  });

  it("is not offered with one profile", async () => {
    server(() => json(PLAN), { profiles: PROFILES.slice(0, 1) });
    renderApp("/accounts");

    await screen.findByText("~/.claude");

    expect(screen.queryByRole("button", { name: "Share history" })).not.toBeInTheDocument();
  });

  it("is off while changing agent files is switched off", async () => {
    server(() => json(PLAN), { writes: false });
    renderApp("/accounts");

    expect(await screen.findByRole("button", { name: "Share history" })).toBeDisabled();
  });
});
