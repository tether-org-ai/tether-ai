import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { json, renderWithProviders, STATUS, stubApi } from "../../test-utils";
import { ToastProvider } from "../ui/toast";
import { TransferButton } from "./transfer-dialog";

afterEach(() => {
  vi.unstubAllGlobals();
});

const account = (id: string, agent: string, over: Record<string, unknown> = {}) => ({
  id,
  agent,
  kind: "config-dir",
  root: `/home/me/.${agent}`,
  title: "Account1",
  email: null,
  display_name: null,
  org_name: null,
  account_uuid: null,
  org_uuid: null,
  agent_version: null,
  sessions: 1,
  writable: true,
  takes_sessions: true,
  ...over,
});

const WORKTREE = "/home/me/api/.claude/worktrees/fix-login";

const CODEX_SESSION_TARGETS = [
  account("claude:~/.claude", "claude", { title: "Iris" }),
  account("claude:desktop/a1/o1", "claude", { kind: "desktop-account", title: "Iris", email: "me@iris.example" }),
  account("claude:desktop/a2/o2", "claude", { kind: "desktop-account", title: "Account1" }),
  account("codex:~/.codex", "codex"),
];

async function open(
  cwd: string,
  from = "claude",
  accounts: object[] = [account("claude:~/.claude", "claude"), account("codex:~/.codex", "codex")],
): Promise<{ asked: string[]; dialog: HTMLElement }> {
  const asked: string[] = [];
  stubApi({
    "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
    "/api/accounts": () => json({ accounts }),
    "POST /api/sessions/abc123/handoff": () => json({ text: "# Handoff: Fix\n\nThe rules made this.", model: null }),
    "POST /api/plans/handoff": async (request) => {
      asked.push(JSON.stringify(await request.json()));
      return json({
        id: "p2",
        kind: "handoff",
        title: "Hand “Fix” over",
        preview: [],
        warnings: [],
        cautions: [],
        next_command: "cd /home/me/api && codex 'Go on'",
        expires_at: "2026-12-10T10:10:00Z",
      });
    },
    "POST /api/plans/transfer": async (request) => {
      asked.push(JSON.stringify(await request.json()));
      return json({
        id: "p1",
        kind: "transfer",
        title: "Send “Fix” to Codex",
        preview: [],
        warnings: [],
        cautions: [],
        expires_at: "2026-12-10T10:10:00Z",
      });
    },
  });
  renderWithProviders(
    <ToastProvider>
      <TransferButton sessionKey="abc123" agent={from} cwd={cwd} disabledReason={undefined} />
    </ToastProvider>,
  );
  const button = await screen.findByRole("button", { name: "Send to another agent" });
  await waitFor(() => {
    expect(button).toBeEnabled();
  });
  await userEvent.click(button);
  return { asked, dialog: await screen.findByRole("dialog", { name: "Send this session to another agent" }) };
}

describe("TransferButton", () => {
  it("sends a session that ran in a worktree to the project folder, and lets the user go back to the worktree", async () => {
    const { asked, dialog } = await open(WORKTREE);
    expect(within(dialog).getByLabelText("Project folder there")).toHaveValue("/home/me/api");
    expect(within(dialog).getByText(/ran in a Claude Code worktree/)).toBeInTheDocument();

    await userEvent.click(within(dialog).getByRole("button", { name: "Use the worktree folder instead" }));
    expect(within(dialog).getByLabelText("Project folder there")).toHaveValue(WORKTREE);
    await userEvent.click(within(dialog).getByRole("button", { name: "Use the project folder" }));
    expect(within(dialog).getByLabelText("Project folder there")).toHaveValue("/home/me/api");

    await userEvent.click(within(dialog).getByRole("button", { name: "Preview" }));
    await screen.findByRole("dialog", { name: "Send “Fix” to Codex" });
    // No folder was chosen: the server picks the project folder itself, after checking the worktree with git.
    expect(asked).toEqual(['{"session":"abc123","target":"codex:~/.codex"}']);
  });

  it("sends the folder the user typed, and the worktree when they went back to it", async () => {
    const { asked, dialog } = await open(WORKTREE);
    await userEvent.click(within(dialog).getByRole("button", { name: "Use the worktree folder instead" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Preview" }));
    await screen.findByRole("dialog", { name: "Send “Fix” to Codex" });
    expect(asked).toEqual([`{"session":"abc123","target":"codex:~/.codex","cwd":"${WORKTREE}"}`]);
  });

  it("offers Claude Code and every Claude Desktop account as places to send a Codex session, told apart", async () => {
    const { asked, dialog } = await open("/home/me/api", "codex", CODEX_SESSION_TARGETS);
    const options = within(within(dialog).getByLabelText("Send to")).getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      "Claude Code: Iris",
      "Claude Desktop: Iris · me@iris.example",
      "Claude Desktop: Account1",
    ]);

    expect(within(dialog).getByText(/It will not show in Claude Desktop/)).toBeInTheDocument();
    await userEvent.selectOptions(within(dialog).getByLabelText("Send to"), "claude:desktop/a2/o2");
    expect(within(dialog).getByText(/Restart Claude Desktop to see it/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Preview" }));
    await screen.findByRole("dialog", { name: "Send “Fix” to Codex" });
    expect(asked).toEqual(['{"session":"abc123","target":"claude:desktop/a2/o2","cwd":"/home/me/api"}']);
  });

  it("offers any agent that can take a session, and none that cannot", async () => {
    const { dialog } = await open("/home/me/api", "claude", [
      account("newcomer:main", "newcomer", { title: "Work" }),
      account("reader:main", "reader", { takes_sessions: false }),
    ]);
    const options = within(within(dialog).getByLabelText("Send to")).getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual(["newcomer: Work"]);
  });

  it("keeps the folder of a session that did not run in a worktree", async () => {
    const { dialog } = await open("/home/me/api");
    expect(within(dialog).getByLabelText("Project folder there")).toHaveValue("/home/me/api");
    expect(within(dialog).queryByRole("button", { name: /worktree|project folder/i })).not.toBeInTheDocument();
  });

  it("sends a short brief the person can change, to the same agent too, and shows how to go on", async () => {
    const { asked, dialog } = await open("/home/me/api");
    expect(within(dialog).queryByLabelText("Brief")).not.toBeInTheDocument();

    await userEvent.click(within(dialog).getByRole("radio", { name: "Short brief" }));
    const brief = await within(dialog).findByLabelText("Brief");
    expect(brief).toHaveValue("# Handoff: Fix\n\nThe rules made this.");
    const options = within(within(dialog).getByLabelText("Send to")).getAllByRole("option");
    expect(options.map((option) => option.getAttribute("value"))).toEqual([
      "codex:~/.codex",
      "claude:~/.claude",
      "file",
    ]);

    await userEvent.clear(brief);
    expect(within(dialog).getByRole("button", { name: "Preview" })).toBeDisabled();
    await userEvent.type(brief, "My words");
    await userEvent.selectOptions(within(dialog).getByLabelText("Send to"), "claude:~/.claude");
    await userEvent.click(within(dialog).getByRole("button", { name: "Preview" }));

    const preview = await screen.findByRole("dialog", { name: "Hand “Fix” over" });
    expect(within(preview).getByText("cd /home/me/api && codex 'Go on'")).toBeInTheDocument();
    expect(within(preview).getByRole("button", { name: "Copy the command" })).toBeInTheDocument();
    expect(asked).toEqual(['{"session":"abc123","target":"claude:~/.claude","cwd":"/home/me/api","text":"My words"}']);
  });

  it("writes the brief to a file for the agent that goes on", async () => {
    const { asked, dialog } = await open("/home/me/api");
    await userEvent.click(within(dialog).getByRole("radio", { name: "Short brief" }));
    await within(dialog).findByLabelText("Brief");
    await userEvent.selectOptions(within(dialog).getByLabelText("Send to"), "file");
    expect(within(dialog).getByLabelText("Go on with")).toHaveValue("codex:~/.codex");
    await userEvent.click(within(dialog).getByRole("button", { name: "Preview" }));

    await screen.findByRole("dialog", { name: "Hand “Fix” over" });
    expect(JSON.parse(asked[0] ?? "")).toEqual({
      session: "abc123",
      output: "file",
      target: "codex:~/.codex",
      cwd: "/home/me/api",
      text: "# Handoff: Fix\n\nThe rules made this.",
    });
  });
});
