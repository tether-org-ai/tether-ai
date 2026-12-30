import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

/** The element a query found, or a failed test when it found none. */
function must<T>(value: T | null | undefined): T {
  if (value === null || value === undefined) throw new Error("expected the element to exist");
  return value;
}

const DETAIL = {
  key: "abc123",
  agent: "claude",
  agent_name: "Claude",
  profile_id: "claude:~/.claude",
  account_email: "me@example.com",
  account_name: null,
  title: "Fix the login bug",
  cwd: "/work/tether",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
  message_count: 3,
  size_bytes: 4096,
  est_tokens: 1500,
  models: ["claude-opus-5-5"],
  surfaces: ["cli"],
  started_in: "cli",
  archived: false,
  listed_in: [],
  history_profiles: [],
  live: false,
  resume_command: "claude --resume abc123",
  sources: [{ path: "/home/me/.claude/projects/-work-tether/abc123.jsonl", role: "transcript" }],
  changes: ["delete", "rename", "edit", "fork"],
};

function msg(index: number, extra: Record<string, unknown> = {}) {
  return {
    id: `m${String(index)}`,
    parent_id: index === 0 ? null : `m${String(index - 1)}`,
    role: index % 2 === 0 ? "user" : "assistant",
    timestamp: "2026-12-10T10:00:00Z",
    model: index % 2 === 0 ? null : "claude-opus-5-5",
    surface: null,
    blocks: [{ type: "text", text: `Message number ${String(index)}` }],
    usage: null,
    other_branches: 0,
    ...extra,
  };
}

const page = (offset: number, count: number, total: number) =>
  json({
    items: Array.from({ length: count }, (_, i) => msg(offset + i)),
    total,
    offset,
    next_offset: offset + count < total ? offset + count : null,
    prev_offset: offset > 0 ? Math.max(0, offset - 200) : null,
    focus: null,
  });

interface Server {
  messageCalls: URLSearchParams[];
}

function server(routes: Record<string, (request: Request) => Response | Promise<Response>> = {}): Server {
  const state: Server = { messageCalls: [] };
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "/api/sessions/abc123": () => json(DETAIL),
    "/api/sessions/abc123/messages": (request) => {
      state.messageCalls.push(new URL(request.url).searchParams);
      return page(0, 3, 3);
    },
    ...routes,
  });
  return state;
}

beforeEach(() => {
  // jsdom lays nothing out: every message would measure 0 high and all of them would count as in view.
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(150);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the session viewer", () => {
  it("shows the title, the line of facts under it and the messages", async () => {
    server();
    const { router } = renderApp("/sessions/abc123");
    const title = await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    expect(router.state.location.pathname).toBe("/sessions/abc123");
    const header = must(title.closest("header"));
    for (const text of ["Claude", "me@example.com", "/work/tether", "3 messages"]) {
      expect(within(header).getByText(text)).toBeInTheDocument();
    }
    expect(within(header).getByText(/^Started Dec \d, \d{2}:\d{2}$/)).toBeInTheDocument();
    expect(await screen.findByText("Message number 0")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(3);
  });

  it("has a breadcrumb back to the list", async () => {
    server();
    renderApp("/sessions/abc123");
    const title = await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    const back = within(must(title.closest("header"))).getByRole("link", { name: "Sessions" });
    expect(back).toHaveAttribute("href", "/");
  });

  it("has Export and Share, which work, and Send to another agent, off while changes are off", async () => {
    server();
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    expect(screen.getByRole("button", { name: "Export" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Share" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Send to another agent" })).toBeDisabled();
  });

  it("says why an agent that is only read cannot be changed, and still sends its sessions on", async () => {
    const why = "Tether.ai reads Cursor's chats and does not change them. Send to another agent to go on.";
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "/api/sessions/abc123": () => json({ ...DETAIL, agent_name: "Cursor", changes: [], read_only_why: why }),
    });
    renderApp("/sessions/abc123");
    const title = await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    expect(await within(must(title.closest("header"))).findByText(why)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toHaveAttribute("title", why);
    expect(screen.getByRole("button", { name: "Send to another agent" })).toBeEnabled();
  });

  it("offers only the changes this agent supports, and says why the others are off", async () => {
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "/api/sessions/abc123": () => json({ ...DETAIL, agent_name: "Newcomer", changes: ["delete"] }),
    });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Delete" })).toBeEnabled();
    });
    for (const name of ["Rename", "Fork", "Prune…"]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
      expect(screen.getByRole("button", { name })).toHaveAttribute(
        "title",
        "Tether.ai can only read Newcomer sessions for now",
      );
    }
    expect(screen.getByRole("button", { name: "Send to another agent" })).toBeEnabled();
  });

  it("has Delete switched off, with the reason, while changes are switched off", async () => {
    server();
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete" })).toHaveAttribute(
      "title",
      "Changing sessions is switched off on this server",
    );
  });

  it("forks without the messages and outputs the person ticked, and leaves the original out of the request", async () => {
    const asked: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "/api/sessions/abc123/messages": () =>
        json({
          items: [
            msg(0),
            msg(1, {
              blocks: [
                { type: "tool_call", id: "c1", name: "Bash", input: { cmd: "ls" } },
                { type: "tool_result", call_id: "c1", output: "a\nb\nc", is_error: false },
              ],
            }),
            msg(2),
          ],
          total: 3,
          offset: 0,
          next_offset: null,
          prev_offset: null,
          focus: null,
        }),
      "POST /api/plans/fork": async (request) => {
        asked.push(JSON.stringify(await request.json()));
        return json({
          id: "p2",
          kind: "fork",
          title: "Fork “Fix the login bug”",
          preview: [
            { path: "/home/me/.claude/projects/-work-tether/new.jsonl", change: "create", summary: "New", diff: null },
          ],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
    });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    await userEvent.click(await screen.findByRole("button", { name: "Prune…" }));
    const preview = await screen.findByRole("button", { name: "Preview the fork" });
    expect(preview).toBeDisabled();
    const removes = await screen.findAllByRole("checkbox", { name: "Remove" });
    await userEvent.click(nth(removes, 2));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Shorten this output" }));
    expect(screen.getByText(/1 message removed, 1 output shortened/)).toBeInTheDocument();
    await userEvent.click(preview);
    await screen.findByRole("dialog", { name: "Fork “Fix the login bug”" });
    expect(asked).toEqual(['{"session":"abc123","remove":["m2"],"trim_outputs":["c1"]}']);
  });

  it("sends the session to another agent after a preview, with the folder it ran in", async () => {
    const asked: string[] = [];
    const account = (id: string, agent: string) => ({
      id,
      agent,
      kind: "config-dir",
      root: `/home/me/.${agent}`,
      label: null,
      email: null,
      display_name: null,
      account_uuid: null,
      org_uuid: null,
      agent_version: null,
      sessions: 1,
      writable: true,
      takes_sessions: true,
    });
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "/api/accounts": () =>
        json({ accounts: [account("claude:~/.claude", "claude"), account("codex:~/.codex", "codex")] }),
      "POST /api/plans/transfer": async (request) => {
        asked.push(JSON.stringify(await request.json()));
        return json({
          id: "p3",
          kind: "transfer",
          title: "Send “Fix the login bug” to Codex",
          preview: [{ path: "/home/me/.codex/sessions/x.jsonl", change: "create", summary: "New", diff: null }],
          warnings: ["2 thinking blocks left out: the agent that wrote them locks them."],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
    });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    const open = await screen.findByRole("button", { name: "Send to another agent" });
    await waitFor(() => {
      expect(open).toBeEnabled();
    });
    await userEvent.click(open);
    const choose = await screen.findByRole("dialog", { name: "Send this session to another agent" });
    expect(within(choose).queryByRole("option", { name: /Claude/ })).not.toBeInTheDocument();
    expect(within(choose).getByLabelText("Project folder there")).toHaveValue("/work/tether");
    await userEvent.click(within(choose).getByRole("button", { name: "Preview" }));
    const dialog = await screen.findByRole("dialog", { name: "Send “Fix the login bug” to Codex" });
    expect(within(dialog).getByText(/2 thinking blocks left out/)).toBeInTheDocument();
    expect(asked).toEqual(['{"session":"abc123","target":"codex:~/.codex","cwd":"/work/tether"}']);
  });

  it("deletes after a preview, offers Undo in a toast and undoes it", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/delete": async (request) => {
        calls.push(`plan ${JSON.stringify(await request.json())}`);
        return json({
          id: "p1",
          kind: "delete",
          title: "Delete “Fix the login bug”",
          preview: [
            {
              path: "/home/me/.claude/projects/-work-tether/abc123.jsonl",
              change: "delete",
              summary: "Moved to the trash, kept for 30 days. `tether undo` brings it back.",
              diff: null,
            },
          ],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
      "POST /api/plans/p1/apply": () => {
        calls.push("apply");
        return json({ job_id: "j1" }, 202);
      },
      "POST /api/operations/op-1/undo": () => {
        calls.push("undo");
        return json({ job_id: "j2" }, 202);
      },
      "/api/jobs/j1": () =>
        json({ id: "j1", status: "done", result: { operation_id: "op-1" }, error: null, error_code: null }),
      "/api/jobs/j2": () => json({ id: "j2", status: "done", result: {}, error: null, error_code: null }),
    });
    const { router } = renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    const dialog = await screen.findByRole("dialog", { name: "Delete “Fix the login bug”" });
    expect(within(dialog).getByText(/kept for 30 days/)).toBeInTheDocument();
    expect(calls).toEqual(['plan {"session":"abc123"}']);
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Session deleted")).toBeInTheDocument();
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("Session restored")).toBeInTheDocument();
    expect(calls).toEqual(['plan {"session":"abc123"}', "apply", "undo"]);
  });

  it("forks after a preview, stays on the session and offers Undo", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/fork": async (request) => {
        calls.push(`plan ${JSON.stringify(await request.json())}`);
        return json({
          id: "p3",
          kind: "fork",
          title: "Fork “Fix the login bug”",
          preview: [
            {
              path: "/home/me/.claude/projects/-work-tether/new.jsonl",
              change: "create",
              summary: "New session",
              diff: null,
            },
          ],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
      "POST /api/plans/p3/apply": () => json({ job_id: "j1" }, 202),
      "/api/jobs/j1": () =>
        json({ id: "j1", status: "done", result: { operation_id: "op-3" }, error: null, error_code: null }),
    });
    const { router } = renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    await userEvent.click(await screen.findByRole("button", { name: "Fork" }));
    const choose = await screen.findByRole("dialog", { name: "Fork this session" });
    expect(within(choose).getByLabelText("Project folder")).toHaveValue("/work/tether");
    await userEvent.click(within(choose).getByRole("button", { name: "Preview" }));
    const dialog = await screen.findByRole("dialog", { name: "Fork “Fix the login bug”" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Session forked")).toBeInTheDocument();
    expect(calls).toEqual(['plan {"session":"abc123"}']);
    expect(router.state.location.pathname).toBe("/sessions/abc123");
  });

  it("forks into another folder, and says in the dialog when the folder is not there", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/fork": async (request) => {
        const body = (await request.json()) as { cwd?: string };
        calls.push(JSON.stringify(body));
        if (body.cwd === "/work/gone")
          return json({ title: "Refused", status: 422, code: "FOLDER_NOT_FOUND", detail: "/work/gone is gone." }, 422);
        return json({
          id: "p4",
          kind: "fork",
          title: "Fork “Fix the login bug”",
          preview: [],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
    });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    await userEvent.click(await screen.findByRole("button", { name: "Fork" }));
    const dialog = await screen.findByRole("dialog", { name: "Fork this session" });
    const folder = within(dialog).getByLabelText("Project folder");
    await userEvent.clear(folder);
    await userEvent.type(folder, "/work/gone");
    await userEvent.click(within(dialog).getByRole("button", { name: "Preview" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("/work/gone is gone.");

    await userEvent.clear(folder);
    await userEvent.type(folder, "/work/clone");
    await userEvent.type(within(dialog).getByLabelText("Name"), "Second try{Enter}");
    await screen.findByRole("dialog", { name: "Fork “Fix the login bug”" });
    expect(calls).toEqual([
      '{"session":"abc123","cwd":"/work/gone"}',
      '{"session":"abc123","title":"Second try","cwd":"/work/clone"}',
    ]);
  });

  it("edits a message after a preview and offers Undo", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/edit": async (request) => {
        calls.push(`plan ${JSON.stringify(await request.json())}`);
        return json({
          id: "p4",
          kind: "edit",
          title: "Edit a message in “Fix the login bug”",
          preview: [
            {
              path: "/home/me/.claude/projects/-work-tether/abc123.jsonl",
              change: "change",
              summary: "Change the text of a user message",
              diff: null,
            },
          ],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
      "POST /api/plans/p4/apply": () => json({ job_id: "j1" }, 202),
      "/api/jobs/j1": () =>
        json({ id: "j1", status: "done", result: { operation_id: "op-4" }, error: null, error_code: null }),
    });
    renderApp("/sessions/abc123");
    await screen.findByText("Message number 0");
    const first = screen.getAllByRole("article")[0];
    await userEvent.click(within(must(first)).getByRole("button", { name: "Edit this message" }));
    const field = await screen.findByRole("textbox", { name: "Text" });
    expect(field).toHaveValue("Message number 0");
    await userEvent.clear(field);
    await userEvent.type(field, "Changed words");
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit a message in “Fix the login bug”" });
    expect(calls).toEqual(['plan {"session":"abc123","message":"m0","text":"Changed words"}']);
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Message changed")).toBeInTheDocument();
  });

  it("has no Edit on messages while changes are switched off", async () => {
    server();
    renderApp("/sessions/abc123");
    await screen.findByText("Message number 0");
    expect(screen.queryByRole("button", { name: "Edit this message" })).not.toBeInTheDocument();
  });

  it("renames after a preview and offers Undo", async () => {
    const calls: string[] = [];
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "POST /api/plans/rename": async (request) => {
        calls.push(`plan ${JSON.stringify(await request.json())}`);
        return json({
          id: "p2",
          kind: "rename",
          title: "Rename “Better name”",
          preview: [
            {
              path: "/home/me/.claude/projects/-work-tether/abc123.jsonl",
              change: "change",
              summary: "Name the session “Better name”",
              diff: null,
            },
          ],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
      "POST /api/plans/p2/apply": () => json({ job_id: "j1" }, 202),
      "/api/jobs/j1": () =>
        json({ id: "j1", status: "done", result: { operation_id: "op-2" }, error: null, error_code: null }),
    });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    await userEvent.click(await screen.findByRole("button", { name: "Rename" }));
    const field = await screen.findByRole("textbox", { name: "Name" });
    expect(field).toHaveValue("Fix the login bug");
    await userEvent.clear(field);
    await userEvent.type(field, "Better name");
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    const dialog = await screen.findByRole("dialog", { name: "Rename “Better name”" });
    expect(calls).toEqual(['plan {"session":"abc123","title":"Better name"}']);
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Session renamed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
  });

  it("lists the details beside the messages: account with its email, the model and where it is stored", async () => {
    server();
    renderApp("/sessions/abc123");
    const details = await screen.findByRole("complementary", { name: "Session details" });
    const list = must(within(details).getByRole("heading", { name: "Details" }).parentElement);
    expect(within(list).getByText("Account").nextElementSibling).toHaveTextContent("me@example.com");
    expect(within(list).getByText("Model").nextElementSibling).toHaveTextContent("claude-opus-5-5");
    expect(within(list).getByText("Stored at").nextElementSibling).toHaveTextContent(
      "~/.claude/projects/-work-tether/abc123.jsonl",
    );
  });

  it("leaves out a detail it has nothing for", async () => {
    server({ "/api/sessions/abc123": () => json({ ...DETAIL, sources: [], models: [], listed_in: [] }) });
    renderApp("/sessions/abc123");
    const details = await screen.findByRole("complementary", { name: "Session details" });
    expect(within(details).queryByText("Stored at")).not.toBeInTheDocument();
    expect(within(details).queryByText("Model")).not.toBeInTheDocument();
    expect(within(details).queryByText("Also in")).not.toBeInTheDocument();
    expect(within(details).getByText("Account")).toBeInTheDocument();
  });

  it("names the other places a session shows up, such as a CLI session that Desktop lists too", async () => {
    server({
      "/api/sessions/abc123": () =>
        json({ ...DETAIL, started_in: "cli", surfaces: ["cli", "desktop"], listed_in: ["claude:desktop/a/o"] }),
    });
    renderApp("/sessions/abc123");
    const details = await screen.findByRole("complementary", { name: "Session details" });
    const list = must(within(details).getByRole("heading", { name: "Details" }).parentElement);
    expect(within(list).getByText("Also in").nextElementSibling).toHaveTextContent("Claude Desktop");
  });

  it("names a surface the session was continued in, and never prints a profile id as a place", async () => {
    server({
      "/api/sessions/abc123": () =>
        json({ ...DETAIL, started_in: "desktop", surfaces: ["desktop", "cli"], listed_in: ["claude:desktop/a/o"] }),
    });
    renderApp("/sessions/abc123");
    const details = await screen.findByRole("complementary", { name: "Session details" });
    const list = must(within(details).getByRole("heading", { name: "Details" }).parentElement);
    expect(within(list).getByText("Also in").nextElementSibling).toHaveTextContent(/^Claude CLI$/);
    expect(details).not.toHaveTextContent("claude:desktop");
  });

  it("names the profiles that share the history of a session", async () => {
    server({
      "/api/sessions/abc123": () =>
        json({ ...DETAIL, history_profiles: ["claude:~/.claude", "claude:~/.claude-work"] }),
    });
    renderApp("/sessions/abc123");
    const list = await screen.findByRole("complementary", { name: "Session details" });

    expect(within(list).getByText("Profiles").nextElementSibling).toHaveTextContent("~/.claude, ~/.claude-work");
  });

  it("shows the resume command and copies it", async () => {
    server();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    renderApp("/sessions/abc123");
    expect(await screen.findByRole("heading", { name: "Resume in Claude" })).toBeInTheDocument();
    expect(await screen.findByText("claude --resume abc123")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Copy the resume command" }));
    expect(writeText).toHaveBeenCalledWith("claude --resume abc123");
    expect(await screen.findByRole("button", { name: "Copy the resume command: copied" })).toBeInTheDocument();
  });

  it("says so when the browser refuses to copy", async () => {
    server();
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockRejectedValue(new Error("no")) },
      configurable: true,
    });
    renderApp("/sessions/abc123");
    await userEvent.click(await screen.findByRole("button", { name: "Copy the resume command" }));
    expect(await screen.findByText(/Could not copy/)).toBeInTheDocument();
  });

  it("has no resume line when the agent cannot say how to resume", async () => {
    server({ "/api/sessions/abc123": () => json({ ...DETAIL, resume_command: null, archived: true }) });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { name: "Fix the login bug" });
    expect(screen.queryByRole("heading", { name: /^Resume in/ })).not.toBeInTheDocument();
    expect(screen.getByText("Archived")).toBeInTheDocument();
    expect(screen.queryByText("In use")).not.toBeInTheDocument();
  });

  it("says the session is in use while its file is changing, and stops saying so afterwards", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let keys = ["abc123"];
    server({ "/api/sessions/in-use": () => json({ keys }) });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { name: "Fix the login bug" });
    expect(await screen.findByText("In use")).toHaveAttribute("title", "Changed in the last 20 seconds");
    keys = ["another"];
    await act(() => vi.advanceTimersByTimeAsync(5_500));
    await waitFor(() => {
      expect(screen.queryByText("In use")).not.toBeInTheDocument();
    });
    vi.useRealTimers();
  });

  it("renders a window of a long session, and loads the page of the messages scrolled to", async () => {
    const state = server({
      "/api/sessions/abc123": () => json({ ...DETAIL, message_count: 1000 }),
      "/api/sessions/abc123/messages": (request) => {
        const url = new URL(request.url);
        state.messageCalls.push(url.searchParams);
        return page(Number(url.searchParams.get("offset")), 200, 1000);
      },
    });
    renderApp("/sessions/abc123");
    await screen.findByText("Message number 0");
    expect(screen.getAllByRole("article").length).toBeLessThan(20);
    expect(state.messageCalls.map((p) => p.get("offset"))).toEqual(["0"]);
    const feed = screen.getByRole("feed", { name: "Messages" });
    act(() => {
      feed.scrollTop = 150 * 250 + 12 * 250;
      fireEvent.scroll(feed);
    });
    expect((await screen.findAllByText(/Message number 2\d\d$/)).length).toBeGreaterThan(0);
    expect(state.messageCalls.map((p) => p.get("offset"))).toContain("200");
  });

  it("opens at the latest messages, and leaves the list alone once the reader scrolls", async () => {
    // jsdom's scrollHeight is 0: make it the list's height, so there is somewhere to scroll to.
    vi.spyOn(Element.prototype, "scrollHeight", "get").mockImplementation(function (this: Element) {
      const inner = this.firstElementChild;
      return inner instanceof HTMLElement ? Number.parseFloat(inner.style.height) || 0 : 0;
    });
    server({
      "/api/sessions/abc123": () => json({ ...DETAIL, message_count: 1000 }),
      "/api/sessions/abc123/messages": (request) =>
        page(Number(new URL(request.url).searchParams.get("offset")), 200, 1000),
    });
    renderApp("/sessions/abc123");
    const feed = await screen.findByRole("feed", { name: "Messages" });
    act(() => {
      fireEvent.scroll(feed);
    });
    expect(await screen.findByText("Message number 999")).toBeInTheDocument();
    expect(screen.queryByText("Message number 0")).not.toBeInTheDocument();

    fireEvent.wheel(feed);
    act(() => {
      feed.scrollTop = 0;
      fireEvent.scroll(feed);
    });
    expect(await screen.findByText("Message number 0")).toBeInTheDocument();
    expect(feed.scrollTop).toBe(0);
  });

  it("shows a failed page with a way to try again", async () => {
    let fail = true;
    server({
      "/api/sessions/abc123/messages": () =>
        fail ? json({ code: "SESSION_UNREADABLE", detail: "The transcript could not be read." }, 500) : page(0, 3, 3),
    });
    renderApp("/sessions/abc123");
    expect(await screen.findByText("The transcript could not be read.")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Message number 0")).toBeInTheDocument();
  });

  it("says when a session has no messages", async () => {
    server({ "/api/sessions/abc123/messages": () => page(0, 0, 0) });
    renderApp("/sessions/abc123");
    expect(await screen.findByText("This session has no messages.")).toBeInTheDocument();
  });

  it("says when the session is not found, and links back to the list", async () => {
    server({
      "/api/sessions/abc123": () => json({ code: "NOT_FOUND", detail: "There is no session with this key." }, 404),
    });
    renderApp("/sessions/abc123");
    expect(await screen.findByRole("heading", { name: "Session not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to sessions" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("says what went wrong when the session cannot be opened, and tries again", async () => {
    let fail = true;
    server({
      "/api/sessions/abc123": () =>
        fail ? json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) : json(DETAIL),
    });
    renderApp("/sessions/abc123");
    expect(await screen.findByRole("heading", { name: "The session could not be opened" })).toBeInTheDocument();
    expect(screen.getByText("The index is busy.")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Fix the login bug" })).toBeInTheDocument();
  });

  it("opens a session from the list", async () => {
    server({
      "/api/sessions": () =>
        json({
          items: [{ ...DETAIL, sources: undefined, resume_command: undefined }],
          total: 1,
          next_cursor: null,
        }),
    });
    renderApp("/");
    await userEvent.click(await screen.findByRole("link", { name: "Fix the login bug" }));
    expect(await screen.findByText("Message number 1")).toBeInTheDocument();
    await waitFor(() => {
      expect(nth(screen.getAllByRole("heading", { level: 1 }), 0)).toHaveTextContent("Fix the login bug");
    });
  });
});

describe("exporting", () => {
  function captureDownloads() {
    const downloads: string[] = [];
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      downloads.push(this.download);
    });
    return downloads;
  }

  it("downloads the Markdown or the UIR file from the menu", async () => {
    const formats: (string | null)[] = [];
    server({
      "/api/sessions/abc123/export": (request) => {
        const format = new URL(request.url).searchParams.get("format");
        formats.push(format);
        return new Response("data", {
          headers: { "content-disposition": `attachment; filename="session.${format === "md" ? "md" : "uir.json"}"` },
        });
      },
    });
    const downloads = captureDownloads();
    renderApp("/sessions/abc123");
    await userEvent.click(await screen.findByRole("button", { name: /Export/ }));
    expect(await screen.findByRole("menuitem", { name: /UIR JSON/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("menuitem", { name: /Markdown/ }));
    expect(await screen.findByText("Exported session.md")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Export/ }));
    await userEvent.click(await screen.findByRole("menuitem", { name: /UIR JSON/ }));
    await waitFor(() => {
      expect(downloads).toEqual(["session.md", "session.uir.json"]);
    });
    expect(formats).toEqual(["md", "uir"]);
  });

  it("says when the export failed, and downloads nothing", async () => {
    server({
      "/api/sessions/abc123/export": () =>
        json({ code: "SESSION_UNREADABLE", detail: "The transcript could not be read." }, 500),
    });
    const downloads = captureDownloads();
    renderApp("/sessions/abc123");
    await userEvent.click(await screen.findByRole("button", { name: /Export/ }));
    await userEvent.click(await screen.findByRole("menuitem", { name: /Markdown/ }));
    expect(await screen.findByText(/Export failed\. The transcript could not be read\./)).toBeInTheDocument();
    expect(downloads).toEqual([]);
  });
});

describe("deep links", () => {
  let scrolls: number[];

  beforeEach(() => {
    scrolls = [];
    // jsdom's scrollHeight is 0, so the virtualizer thinks there is nowhere to scroll to: make it the list's height.
    vi.spyOn(Element.prototype, "scrollHeight", "get").mockImplementation(function (this: Element) {
      const inner = this.firstElementChild;
      return inner instanceof HTMLElement ? Number.parseFloat(inner.style.height) || 0 : 0;
    });
    // jsdom has no Element.scrollTo: this one moves the scroll position and says so, as a browser does.
    Object.defineProperty(Element.prototype, "scrollTo", {
      configurable: true,
      value(this: Element, options: ScrollToOptions) {
        scrolls.push(options.top ?? 0);
        this.scrollTop = options.top ?? 0;
        this.dispatchEvent(new Event("scroll"));
      },
    });
  });

  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, "scrollTo");
  });

  const long = (around: (request: Request) => Response | Promise<Response>) =>
    server({
      "/api/sessions/abc123": () => json({ ...DETAIL, message_count: 1000 }),
      "/api/sessions/abc123/messages": (request) => {
        const url = new URL(request.url);
        if (url.searchParams.has("around")) return around(request);
        return page(Number(url.searchParams.get("offset")), 200, 1000);
      },
    });

  it("opens at the message, scrolled to and highlighted", async () => {
    const asked: (string | null)[] = [];
    long((request) => {
      asked.push(new URL(request.url).searchParams.get("around"));
      return json({
        items: Array.from({ length: 200 }, (_, i) => msg(400 + i)),
        total: 1000,
        offset: 400,
        next_offset: 600,
        prev_offset: 200,
        focus: "m450",
      });
    });
    renderApp("/sessions/abc123?m=m450");
    const text = await screen.findByText("Message number 450");
    const article = text.closest("article");
    expect(article).not.toBeNull();
    expect(article).toHaveAttribute("data-highlighted", "true");
    expect(asked).toEqual(["m450"]);
    expect(scrolls.length).toBeGreaterThan(0);
    expect(screen.queryByText("Message number 0")).not.toBeInTheDocument();
    expect(screen.getAllByRole("article").length).toBeLessThan(20);
  });

  it("does not highlight any other message", async () => {
    long(() =>
      json({
        items: Array.from({ length: 200 }, (_, i) => msg(400 + i)),
        total: 1000,
        offset: 400,
        next_offset: 600,
        prev_offset: 200,
        focus: "m450",
      }),
    );
    renderApp("/sessions/abc123?m=m450");
    await screen.findByText("Message number 450");
    const marked = document.querySelectorAll("[data-highlighted]");
    expect(marked).toHaveLength(1);
  });

  it("says when the message is on another branch, and shows the session from the top", async () => {
    long(() => json({ code: "NOT_FOUND", detail: "That message is not on the session's active path." }, 404));
    renderApp("/sessions/abc123?m=elsewhere");
    expect(await screen.findByText(/not on this session's main path/)).toBeInTheDocument();
    expect(await screen.findByText("Message number 0")).toBeInTheDocument();
    expect(scrolls.every((top) => top === 0)).toBe(true);
  });

  it("says when the lookup itself failed", async () => {
    long(() => json({ code: "SESSION_UNREADABLE", detail: "The transcript could not be read." }, 500));
    renderApp("/sessions/abc123?m=m9");
    expect(await screen.findAllByText("The transcript could not be read.")).not.toHaveLength(0);
  });

  it("copies a link to a message that comes back to the same place", async () => {
    server();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    renderApp("/sessions/abc123");
    const buttons = await screen.findAllByRole("button", { name: "Copy a link to this message" });
    await userEvent.click(nth(buttons, 1));
    expect(await screen.findByText("Link to the message copied")).toBeInTheDocument();
    const copied = new URL(String(writeText.mock.calls[0]?.[0]));
    expect(copied.pathname).toBe("/sessions/abc123");
    expect(copied.searchParams.get("m")).toContain("m1");
  });

  it("has the other-account button off when the session is in no Desktop account, and when changes are off", async () => {
    server();
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    const button = await screen.findByRole("button", { name: "Other account…" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", "Changing sessions is switched off on this server");
  });

  it("moves a Desktop session to another account after a preview", async () => {
    const calls: string[] = [];
    const account = (id: string, email: string) => ({
      id,
      agent: "claude",
      kind: "desktop-account",
      root: `/home/me/${id}`,
      label: null,
      email,
      display_name: null,
      account_uuid: null,
      org_uuid: null,
      agent_version: null,
      sessions: 1,
      writable: false,
      takes_sessions: false,
    });
    server({
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      "/api/sessions/abc123": () => json({ ...DETAIL, listed_in: ["acct-a"] }),
      "/api/accounts": () =>
        json({ accounts: [account("acct-a", "a@example.com"), account("acct-b", "b@example.com")] }),
      "POST /api/plans/account_move": async (request) => {
        calls.push(JSON.stringify(await request.json()));
        return json({
          id: "p9",
          kind: "account_move",
          title: "Move “Fix the login bug” to b@example.com",
          preview: [{ path: "/home/me/acct-b/local_x.json", change: "create", summary: "Appears", diff: null }],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-10T10:10:00Z",
        });
      },
      "POST /api/plans/p9/apply": () => json({ job_id: "j9" }, 202),
      "/api/jobs/j9": () =>
        json({ id: "j9", status: "done", result: { operation_id: "op-9" }, error: null, error_code: null }),
    });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { level: 1, name: "Fix the login bug" });
    const open = await screen.findByRole("button", { name: "Other account…" });
    await waitFor(() => {
      expect(open).toBeEnabled();
    });
    await userEvent.click(open);
    const choose = await screen.findByRole("dialog", { name: "Put this session in another account" });
    expect(within(choose).getByRole("button", { name: "Preview" })).toBeDisabled();
    expect(within(choose).queryByRole("option", { name: "a@example.com" })).not.toBeInTheDocument();
    await userEvent.selectOptions(within(choose).getByRole("combobox", { name: "To" }), "acct-b");
    await userEvent.click(within(choose).getByRole("button", { name: "Preview" }));
    const dialog = await screen.findByRole("dialog", { name: "Move “Fix the login bug” to b@example.com" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Session moved")).toBeInTheDocument();
    expect(calls).toEqual(['{"session":"abc123","target":"acct-b"}']);
  });
});
