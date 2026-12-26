import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../lib/problem";
import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

// jsdom's File cannot be the body of a Request (Vitest cannot read its bytes), so the upload is stubbed at its edge.
const uploads = vi.hoisted(() => vi.fn());
vi.mock("../lib/sharing", async (original) => ({
  ...(await original<typeof import("../lib/sharing")>()),
  uploadPackage: uploads,
}));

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
  models: [],
  surfaces: ["cli"],
  started_in: "cli",
  archived: false,
  listed_in: [],
  live: false,
  resume_command: null,
  sources: [{ path: "/home/me/.claude/projects/-work-tether/abc123.jsonl", role: "transcript" }],
};

const CHECK = {
  shared_by: "Dana",
  cwd: "/work/tether",
  repo: {
    remote_url: "https://github.com/acme/billing.git",
    remote_key: "github.com/acme/billing",
    branch: "main",
    commit: "a".repeat(40),
    dirty: true,
  },
  media: [],
};

const EMPTY_PAGE = { items: [], total: 0, offset: 0, next_offset: null, prev_offset: null, focus: null };

const MANIFEST = {
  format: 1,
  uir_version: "1.0",
  package_id: "01J0000000000000000000000X",
  shared_by: "Dana",
  shared_at: "2026-12-18T10:00:00Z",
  note: "Look at the retry loop",
  source: { agent: "claude", agent_version: null, native_id: "n1", paths: [] },
  title: "Fix the login bug",
  cwd: "/home/dana/billing",
  repo: {
    remote_url: "https://github.com/acme/billing.git",
    remote_key: "github.com/acme/billing",
    branch: "main",
    commit: "b".repeat(40),
    dirty: false,
  },
  counts: { messages: 12 },
  redactions: 1,
  files: {},
};

const ACCOUNT = {
  id: "claude:~/.claude",
  agent: "claude",
  kind: "config-dir",
  root: "/home/me/.claude",
  label: null,
  email: null,
  display_name: null,
  account_uuid: null,
  org_uuid: null,
  agent_version: null,
  sessions: 3,
  writable: true,
};

afterEach(() => {
  vi.unstubAllGlobals();
  uploads.mockReset();
});

describe("sharing a session", () => {
  type Answer = (request: Request) => Response | Promise<Response>;

  /** Open the share dialog of a session, with what the server answers to a count and to the download. */
  async function openShare(answers: Record<string, Answer> = {}, check: object = CHECK) {
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    const saved: unknown[] = [];
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
      "/api/sessions/abc123": () => json(DETAIL),
      "/api/sessions/abc123/messages": () => json(EMPTY_PAGE),
      "/api/sessions/abc123/share/check": () => json(check),
      "POST /api/sessions/abc123/share": async (request) => {
        saved.push(await request.json());
        return new Response("zip", {
          headers: { "content-disposition": 'attachment; filename="fix-the-login-bug.tether"' },
        });
      },
      ...answers,
    });
    renderApp("/sessions/abc123");
    await userEvent.click(await screen.findByRole("button", { name: "Share" }));
    const dialog = await screen.findByRole("dialog", { name: "Share this session" });
    await within(dialog).findByLabelText("Text to hide (optional)");
    return { dialog, saved };
  }

  function hideTexts(dialog: HTMLElement, text: string) {
    fireEvent.change(within(dialog).getByLabelText("Text to hide (optional)"), { target: { value: text } });
  }

  it("counts the text to hide, and saves the file only after Proceed", async () => {
    const asked: unknown[] = [];
    const { dialog, saved } = await openShare({
      "POST /api/sessions/abc123/share/find": async (request) => {
        asked.push(await request.json());
        return json({
          found: [
            { conversation: 3, records: 5, left: 0 },
            { conversation: 0, records: 1, left: 2 },
            { conversation: 0, records: 0, left: 0 },
          ],
        });
      },
    });
    expect(within(dialog).getByText("github.com/acme/billing")).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Note (optional)"), "see line 40");
    hideTexts(dialog, "hunter22\n\n  acme corp \nhunter22\nTypo");

    await userEvent.click(within(dialog).getByRole("button", { name: "Find this text" }));

    const rows = await within(dialog).findAllByRole("listitem");
    expect(asked).toEqual([{ texts: ["hunter22", "acme corp", "Typo"] }]);
    expect(nth(rows, 0)).toHaveTextContent("hunter22Found 8 times: 3 in the conversation, 5 in the data behind it.");
    expect(nth(rows, 1)).toHaveTextContent("Found 1 time, in the data behind the conversation.");
    expect(nth(rows, 1)).toHaveTextContent("It stays in 2 ids, names, numbers or pictures");
    expect(nth(rows, 2)).toHaveTextContent("Not found");
    expect(saved).toEqual([]);

    await userEvent.click(within(dialog).getByRole("button", { name: "Proceed" }));

    expect(await screen.findByText("Saved fix-the-login-bug.tether")).toBeInTheDocument();
    expect(saved).toEqual([{ shared_by: "Dana", note: "see line 40", hide_texts: ["hunter22", "acme corp", "Typo"] }]);
  });

  it("goes back with everything that was typed still there", async () => {
    const { dialog, saved } = await openShare({
      "POST /api/sessions/abc123/share/find": () => json({ found: [{ conversation: 0, records: 0, left: 0 }] }),
    });
    hideTexts(dialog, "Hunter");
    await userEvent.click(within(dialog).getByRole("button", { name: "Find this text" }));
    await userEvent.click(await within(dialog).findByRole("button", { name: "Back" }));
    expect(within(dialog).getByLabelText("Text to hide (optional)")).toHaveValue("Hunter");
    expect(within(dialog).getByLabelText("Shared as")).toHaveValue("Dana");
    expect(saved).toEqual([]);
  });

  it("saves straight away when there is nothing to hide", async () => {
    const { dialog, saved } = await openShare({}, { ...CHECK, repo: null, media: ["/w/a.png"] });
    expect(within(dialog).getByText(/not a git repository/)).toBeInTheDocument();
    expect(within(dialog).getByText(/Text inside a picture is not searched/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Save the file" }));
    await waitFor(() => {
      expect(saved).toEqual([{ shared_by: "Dana", note: null, hide_texts: [] }]);
    });
  });

  it("says which text is too short, and does not look for it", async () => {
    const { dialog } = await openShare();
    hideTexts(dialog, "hunter22\nab");
    expect(within(dialog).getByRole("alert")).toHaveTextContent("“ab” is too short. Use at least 3 characters.");
    expect(within(dialog).getByRole("button", { name: "Find this text" })).toBeDisabled();
  });

  it("warns when the name it is shared as holds the text", async () => {
    const { dialog } = await openShare({
      "POST /api/sessions/abc123/share/find": () => json({ found: [{ conversation: 1, records: 0, left: 0 }] }),
    });
    hideTexts(dialog, "Dana");
    await userEvent.click(within(dialog).getByRole("button", { name: "Find this text" }));
    expect(await within(dialog).findByText(/The name you share it as, “Dana”, has this text/)).toBeInTheDocument();
  });

  it("shows why the count failed and lets the person try again", async () => {
    const { dialog } = await openShare({
      "POST /api/sessions/abc123/share/find": () =>
        json({ title: "Cannot read", detail: "This session cannot be read.", code: "SESSION_UNREADABLE" }, 422),
    });
    hideTexts(dialog, "hunter22");
    await userEvent.click(within(dialog).getByRole("button", { name: "Find this text" }));
    expect(await within(dialog).findByText("This session cannot be read.")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Find this text" })).toBeEnabled();
  });
});

const FOLDERS: Record<string, unknown> = {
  "/home/me": {
    path: "/home/me",
    parent: null,
    folders: [
      { name: "locked", path: "/home/me/locked" },
      { name: "work", path: "/home/me/work" },
    ],
  },
  "/home/me/work": {
    path: "/home/me/work",
    parent: "/home/me",
    folders: [{ name: "billing", path: "/home/me/work/billing" }],
  },
  "/home/me/work/billing": { path: "/home/me/work/billing", parent: "/home/me/work", folders: [] },
};

/** Browse to the billing folder and choose it. */
async function chooseBilling() {
  await userEvent.click(await screen.findByRole("button", { name: "Choose a folder" }));
  const browser = await screen.findByRole("dialog", { name: "Choose a folder" });
  await userEvent.click(await within(browser).findByRole("button", { name: "work" }));
  await userEvent.click(await within(browser).findByRole("button", { name: "billing" }));
  expect(await within(browser).findByText("There are no folders in here.")).toBeInTheDocument();
  await userEvent.click(within(browser).getByRole("button", { name: "Choose this folder" }));
}

describe("a package someone sent", () => {
  function server(extra: Record<string, (request: Request) => Response | Promise<Response>> = {}) {
    return stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json({ ...STATUS, writes_enabled: true }),
      ...EMPTY_SESSIONS,
      "/api/accounts": () => json({ accounts: [ACCOUNT] }),
      "/api/packages/01J0000000000000000000000X": () =>
        json({ manifest: MANIFEST, title: "Fix the login bug", opened_at: null }),
      "/api/packages/01J0000000000000000000000X/messages": () => json(EMPTY_PAGE),
      "/api/folders": (request) => {
        const path = new URL(request.url).searchParams.get("path") ?? "/home/me";
        return FOLDERS[path] === undefined
          ? json({ code: "NOT_FOUND", detail: "This folder cannot be opened.", status: 404 }, 404)
          : json(FOLDERS[path]);
      },
      ...extra,
    });
  }

  it("says who shared it and that it is not added anywhere, and suggests no folder", async () => {
    server();
    renderApp("/packages/01J0000000000000000000000X");
    expect(await screen.findByRole("heading", { level: 1, name: "Fix the login bug" })).toBeInTheDocument();
    expect(screen.getByText(/Not added to any agent yet/)).toBeInTheDocument();
    expect(screen.getByText("Dana")).toBeInTheDocument();
    expect(screen.getByText("Look at the retry loop")).toBeInTheDocument();
    expect(screen.getByText("No folder chosen yet")).toBeInTheDocument();
    expect(screen.getByText("github.com/acme/billing")).toBeInTheDocument();
    expect(screen.queryByText("/home/dana/billing")).not.toBeInTheDocument();
    expect(screen.queryByText(/git -C/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Preview" })).toBeDisabled();
  });

  it("browses the folders, goes back up, says when one cannot be opened, and keeps the choice on cancel", async () => {
    server();
    renderApp("/packages/01J0000000000000000000000X");
    await chooseBilling();
    expect(await screen.findByText("/home/me/work/billing")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Change" }));
    const browser = await screen.findByRole("dialog", { name: "Choose a folder" });
    // It opens where the last choice was.
    expect(await within(browser).findByText("/home/me/work/billing")).toBeInTheDocument();
    await userEvent.click(within(browser).getByRole("button", { name: "Up one folder" }));
    expect(await within(browser).findByRole("button", { name: "billing" })).toBeInTheDocument();
    await userEvent.click(within(browser).getByRole("button", { name: "Up one folder" }));
    await userEvent.click(await within(browser).findByRole("button", { name: "locked" }));
    expect(await within(browser).findByRole("alert")).toHaveTextContent("This folder cannot be opened.");
    expect(within(browser).getByRole("button", { name: "Choose this folder" })).toBeDisabled();
    await userEvent.click(within(browser).getByRole("button", { name: "Cancel" }));
    expect(screen.getByText("/home/me/work/billing")).toBeInTheDocument();
  });

  it("adds it to the agent after a preview, with the folder the person chose", async () => {
    const asked: unknown[] = [];
    server({
      "POST /api/plans/import": async (request) => {
        asked.push(await request.json());
        return json({
          id: "p1",
          kind: "import",
          title: "Add “Fix the login bug” to Claude",
          preview: [
            {
              path: "/home/me/.claude/projects/-work-billing/n.jsonl",
              change: "create",
              summary: "New session",
              diff: null,
            },
          ],
          warnings: [],
          cautions: [],
          expires_at: "2026-12-18T10:10:00Z",
        });
      },
      "POST /api/plans/p1/apply": () => json({ job_id: "j1" }, 202),
      "/api/jobs/j1": () =>
        json({ id: "j1", status: "done", result: { operation_id: "op-1" }, error: null, error_code: null }),
    });
    renderApp("/packages/01J0000000000000000000000X");
    await chooseBilling();
    await userEvent.click(await screen.findByRole("button", { name: "Preview" }));
    const dialog = await screen.findByRole("dialog", { name: "Add “Fix the login bug” to Claude" });
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Session added")).toBeInTheDocument();
    expect(asked).toEqual([
      { package: "01J0000000000000000000000X", target: "claude:~/.claude", cwd: "/home/me/work/billing" },
    ]);
  });

  it("offers every account, Claude Desktop ones too, and says where the session will show", async () => {
    const asked: unknown[] = [];
    const desktop = { ...ACCOUNT, kind: "desktop-account" };
    server({
      "/api/accounts": () =>
        json({
          accounts: [
            { ...ACCOUNT, id: "codex:~/.codex", agent: "codex", title: "Yasser" },
            { ...ACCOUNT, title: "Iris" },
            { ...desktop, id: "claude:desktop/a1/o1", title: "Iris", email: "me@iris.example" },
            { ...desktop, id: "claude:desktop/a2/o2", title: "Account1" },
          ],
        }),
      "POST /api/plans/import": async (request) => {
        asked.push(await request.json());
        return json({ code: "UNSUPPORTED", detail: "stop here", status: 422 }, 422);
      },
    });
    renderApp("/packages/01J0000000000000000000000X");
    const choice = await screen.findByLabelText("Add to");
    await waitFor(() => {
      expect(
        within(choice)
          .getAllByRole("option")
          .map((option) => option.textContent),
      ).toEqual([
        "Claude Code: Iris",
        "Claude Desktop: Iris · me@iris.example",
        "Claude Desktop: Account1",
        "Codex: Yasser",
      ]);
    });
    expect(screen.getByText(/It will not show in Claude Desktop/)).toBeInTheDocument();

    await userEvent.selectOptions(choice, "claude:desktop/a2/o2");
    expect(screen.queryByText(/It will not show in Claude Desktop/)).not.toBeInTheDocument();
    expect(screen.getByText(/Restart Claude Desktop to see it/)).toBeInTheDocument();
    await chooseBilling();
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    await waitFor(() => {
      expect(asked).toEqual([
        { package: "01J0000000000000000000000X", target: "claude:desktop/a2/o2", cwd: "/home/me/work/billing" },
      ]);
    });
  });

  it("tells the reason when a file is not a package", async () => {
    uploads.mockRejectedValueOnce(
      new ApiError({ status: 422, code: "PACKAGE_INVALID", message: "This file is not a zip." }),
    );
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
    });
    renderApp("/");
    await userEvent.upload(await screen.findByLabelText("Choose a .tether file"), new File(["nope"], "x.tether"));
    expect(await screen.findByText(/This file is not a zip\./)).toBeInTheDocument();
  });

  it("opens the package it was given and shows it", async () => {
    uploads.mockResolvedValueOnce({ manifest: MANIFEST, title: "Fix the login bug", opened_at: null });
    server();
    renderApp("/");
    await userEvent.upload(await screen.findByLabelText("Choose a .tether file"), new File(["zip"], "x.tether"));
    expect(await screen.findByRole("heading", { level: 1, name: "Fix the login bug" })).toBeInTheDocument();
    expect(screen.getByText(/Not added to any agent yet/)).toBeInTheDocument();
  });
});

describe("opening by drop", () => {
  it("opens a file dropped on the Sessions screen", async () => {
    uploads.mockResolvedValueOnce({ manifest: MANIFEST, title: "Fix the login bug", opened_at: null });
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
      "/api/accounts": () => json({ accounts: [ACCOUNT] }),
      "/api/packages/01J0000000000000000000000X": () =>
        json({ manifest: MANIFEST, title: "Fix the login bug", opened_at: null }),
      "/api/packages/01J0000000000000000000000X/messages": () => json(EMPTY_PAGE),
    });
    renderApp("/");
    const heading = await screen.findByRole("heading", { level: 1, name: "Sessions" });
    const file = new File(["zip"], "x.tether");
    fireEvent.drop(heading, { dataTransfer: { files: [file], types: ["Files"] } });
    expect(await screen.findByText(/Not added to any agent yet/)).toBeInTheDocument();
    expect(uploads).toHaveBeenCalledWith(file);
  });
});
