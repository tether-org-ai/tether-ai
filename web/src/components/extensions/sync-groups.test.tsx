import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, json, renderWithProviders, STATUS, stubApi } from "../../test-utils";
import { SyncGroups } from "./sync-groups";

afterEach(() => {
  vi.unstubAllGlobals();
});

const CLAUDE = "claude:~/.claude";
const CODEX = "codex:~/.codex";

const place = (profile_id: string, agent_name: string, path: string, items: string[]) => ({
  profile_id,
  agent: profile_id.split(":")[0] ?? "",
  agent_name,
  path,
  items,
});

const PLACES = [
  place(CLAUDE, "Claude", "~/.claude", ["notes", "review"]),
  place(CODEX, "Codex", "~/.codex", ["local"]),
];

const GROUP = {
  name: "core",
  source: CLAUDE,
  profiles: [CLAUDE, CODEX],
  items: ["review", "ghost"],
  off: 1,
  rows: [
    {
      item: "review",
      cells: { [CLAUDE]: { state: "source", reason: null }, [CODEX]: { state: "differs", reason: null } },
    },
    {
      item: "ghost",
      cells: {
        [CLAUDE]: { state: "impossible", reason: "Claude does not have it." },
        [CODEX]: { state: "impossible", reason: "Claude does not have it." },
      },
    },
  ],
};

const PLAN = {
  id: "plan-1",
  kind: "skill_sync",
  title: "Fix drift in core",
  preview: [{ path: "~/.codex/skills/review", change: "change", summary: "Replace the skill “review”", diff: null }],
  warnings: [],
  cautions: [],
  snapshot_bytes: 0,
  expires_at: "2026-12-30T12:10:00Z",
};

function server(groups: unknown[] = [GROUP], status: object = { writes_enabled: true }) {
  const sent: { url: string; method: string; body: unknown }[] = [];
  const record = async (request: Request) => {
    const text = await request.text();
    sent.push({
      url: new URL(request.url).pathname,
      method: request.method,
      body: text === "" ? null : (JSON.parse(text) as unknown),
    });
  };
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json({ ...STATUS, ...status }),
    "GET /api/sync": () => json({ places: PLACES, groups }),
    "PUT /api/sync/skills/more": async (request) => {
      await record(request);
      return json({ ...GROUP, name: "more" });
    },
    "DELETE /api/sync/skills/core": async (request) => {
      await record(request);
      return new Response(null, { status: 204 });
    },
    "POST /api/plans/skill_sync": async (request) => {
      await record(request);
      return json(PLAN);
    },
    "POST /api/plans/plan-1/apply": async (request) => {
      await record(request);
      return json({ job_id: "j1" }, 202);
    },
    "/api/jobs/j1": () =>
      json({ id: "j1", status: "done", result: { operation_id: "op-1" }, error: null, error_code: null }),
  });
  return sent;
}

const card = async () => screen.findByRole("region", { name: "Group core" });

describe("sync groups", () => {
  it("shows the state of every item in every place, and why one is not possible", async () => {
    server();

    renderWithProviders(<SyncGroups kind="skills" />);

    const group = await card();
    expect(within(group).getByText("Made like Claude (~/.claude).")).toBeInTheDocument();
    expect(within(group).getByText("1 to fix")).toBeInTheDocument();
    const table = within(group).getByRole("table");
    expect(within(table).getByRole("row", { name: /review/ })).toHaveTextContent("SourceDiffers");
    expect(within(table).getByRole("row", { name: /ghost/ })).toHaveTextContent("Not possibleNot possible");
    expect(within(group).getByText("ghost: Claude does not have it.")).toBeInTheDocument();
  });

  it("fixes the drift through the usual preview", async () => {
    const user = userEvent.setup();
    const sent = server();
    renderWithProviders(<SyncGroups kind="skills" />);

    await user.click(within(await card()).getByRole("button", { name: "Fix drift" }));
    const dialog = await screen.findByRole("dialog", { name: "Fix drift in core" });
    await user.click(within(dialog).getByRole("button", { name: "Apply" }));

    expect(await screen.findByText("Drift fixed")).toBeInTheDocument();
    expect(sent.map((request) => [request.url, request.body])).toEqual([
      ["/api/plans/skill_sync", { group: "core" }],
      ["/api/plans/plan-1/apply", null],
    ]);
  });

  it("adds a group of the source's own skills", async () => {
    const user = userEvent.setup();
    const sent = server([]);
    renderWithProviders(<SyncGroups kind="skills" />);

    await user.click(await screen.findByRole("button", { name: "Add a group" }));
    const dialog = await screen.findByRole("dialog", { name: "Add a sync group" });
    const save = within(dialog).getByRole("button", { name: "Save the group" });
    expect(save).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Name"), "more");
    await user.click(within(dialog).getByRole("checkbox", { name: "Codex (~/.codex)" }));
    expect(within(dialog).queryByRole("checkbox", { name: "local" })).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("checkbox", { name: "notes" }));
    await user.click(save);

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(sent).toEqual([
      {
        url: "/api/sync/skills/more",
        method: "PUT",
        body: { items: ["notes"], profiles: [CLAUDE, CODEX], source: CLAUDE },
      },
    ]);
  });

  it("asks before removing a group, and says that no file changes", async () => {
    const user = userEvent.setup();
    const sent = server();
    renderWithProviders(<SyncGroups kind="skills" />);

    await user.click(within(await card()).getByRole("button", { name: "Remove" }));
    const dialog = await screen.findByRole("dialog", { name: "Remove the group “core”?" });
    expect(dialog).toHaveTextContent("No skill is deleted or changed.");
    expect(sent).toEqual([]);
    await user.click(within(dialog).getByRole("button", { name: "Remove the group" }));

    await waitFor(() => {
      expect(sent.map((request) => request.method)).toEqual(["DELETE"]);
    });
  });

  it("cannot fix anything while writes are off", async () => {
    server([GROUP], { writes_enabled: false });

    renderWithProviders(<SyncGroups kind="skills" />);

    const button = within(await card()).getByRole("button", { name: "Fix drift" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", "Changing agent files is switched off on this server");
  });

  it("says when a group is in sync", async () => {
    server([{ ...GROUP, off: 0 }]);

    renderWithProviders(<SyncGroups kind="skills" />);

    const group = await card();
    expect(within(group).getByText("In sync")).toBeInTheDocument();
    expect(within(group).getByRole("button", { name: "Fix drift" })).toBeDisabled();
  });
});
