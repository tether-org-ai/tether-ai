import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

const NOW = new Date().toISOString();
const LATER = new Date(Date.now() + 86_400_000).toISOString();

const signIn = (over: Record<string, unknown>) => ({
  id: "s-me",
  created_at: NOW,
  last_seen_at: NOW,
  expires_at: LATER,
  user_agent: "Mozilla/5.0 (X11; Linux x86_64) Firefox/140.0",
  client_addr: "127.0.0.1",
  current: true,
  ...over,
});

type Handler = (request: Request) => Response | Promise<Response>;

/** The server, with a username, a list of sign-ins and a "signed in" flag it changes as the calls come in. */
function server(routes: Record<string, Handler> = {}) {
  const state = {
    username: "yasser",
    signedIn: true,
    signIns: [signIn({}), signIn({ id: "s-other", current: false, client_addr: "10.0.0.5", user_agent: "curl/8.5.0" })],
  };
  const calls: { what: string; body?: unknown }[] = [];
  stubApi({
    "/api/auth/status": () => authStatus(false, state.signedIn ? state.username : null),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "GET /api/auth/account": () =>
      json({
        username: state.username,
        created_at: "2026-12-10T09:00:00Z",
        password_changed_at: "2026-12-12T09:00:00Z",
      }),
    "GET /api/auth/sessions": () => json(state.signIns),
    "PATCH /api/auth/account": async (request) => {
      const body = (await request.json()) as { new_username?: string; new_password?: string };
      calls.push({ what: "change", body });
      if (body.new_username !== undefined) state.username = body.new_username;
      return json({
        username: state.username,
        created_at: "2026-12-10T09:00:00Z",
        password_changed_at: NOW,
        username_changed: body.new_username !== undefined,
        password_changed: body.new_password !== undefined,
        other_sessions_ended: body.new_password === undefined ? 0 : 1,
      });
    },
    "DELETE /api/auth/sessions/s-other": () => {
      calls.push({ what: "end s-other" });
      state.signIns = state.signIns.filter((s) => s.id !== "s-other");
      return new Response(null, { status: 204 });
    },
    "DELETE /api/auth/sessions/s-me": () => {
      calls.push({ what: "end s-me" });
      state.signedIn = false;
      return new Response(null, { status: 204 });
    },
    "DELETE /api/auth/sessions": () => {
      calls.push({ what: "end all" });
      state.signedIn = false;
      return json({ ended: 2 });
    },
    "GET /api/accounts": () =>
      json({
        accounts: [
          {
            id: "p-claude",
            agent: "claude",
            agent_name: "Claude",
            kind: "config-dir",
            root: "/home/me/.claude",
            title: "personal",
            email: null,
            display_name: null,
            org_name: null,
            account_uuid: null,
            org_uuid: null,
            agent_version: "2.1.339",
            writable: false,
            sessions: 1234,
          },
          {
            id: "p-codex",
            agent: "codex",
            agent_name: "Codex",
            kind: "config-dir",
            root: "/home/me/.codex",
            title: "Account1",
            email: null,
            display_name: null,
            org_name: null,
            account_uuid: null,
            org_uuid: null,
            agent_version: null,
            writable: false,
            sessions: 2,
          },
        ],
      }),
    ...routes,
  });
  return { state, calls };
}

/** The section under a heading, so two forms with a "Current password" box can be told apart. */
const form = async (name: string) => within(await screen.findByRole("form", { name }));

describe("the settings screen, account tab", () => {
  it("shows the account, its dates and the active sign-ins", async () => {
    server();
    renderApp("/settings");
    expect(await screen.findByText(/The admin account was created/)).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Active sign-ins" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(within(table).getByText("This browser")).toBeInTheDocument();
    expect(within(table).getByText("Firefox")).toBeInTheDocument();
    expect(within(table).getByText("curl")).toBeInTheDocument();
    expect(within(table).getByText("10.0.0.5")).toBeInTheDocument();
  });

  it("is reached from the account menu, not from the navigation rail", async () => {
    server();
    renderApp("/settings");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).queryByRole("link", { name: "Settings" })).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: /signed in as yasser/ }));
    expect(await screen.findByRole("menuitem", { name: "Settings" })).toBeInTheDocument();
  });

  it("changes the username with the current password, and the top bar shows the new name", async () => {
    const { calls } = server();
    renderApp("/settings");
    const username = await form("Username");
    await userEvent.type(username.getByLabelText("New username"), "admin2");
    await userEvent.type(username.getByLabelText("Current password"), "correct horse battery");
    await userEvent.click(username.getByRole("button", { name: "Change username" }));
    expect(await screen.findByText("The username is now admin2.")).toBeInTheDocument();
    expect(calls).toEqual([
      { what: "change", body: { current_password: "correct horse battery", new_username: "admin2" } },
    ]);
    expect(await screen.findByRole("button", { name: /signed in as admin2/ })).toBeInTheDocument();
    expect(username.getByLabelText("New username")).toHaveValue("");
    expect(username.getByLabelText("Current password")).toHaveValue("");
  });

  it("puts a wrong current password on its own box and keeps what was typed", async () => {
    server({
      "PATCH /api/auth/account": () =>
        json({ code: "WRONG_CURRENT_PASSWORD", detail: "The current password is wrong." }, 403),
    });
    renderApp("/settings");
    const username = await form("Username");
    await userEvent.type(username.getByLabelText("New username"), "admin2");
    await userEvent.type(username.getByLabelText("Current password"), "nope");
    await userEvent.click(username.getByRole("button", { name: "Change username" }));
    expect(await username.findByText("The current password is wrong.")).toBeInTheDocument();
    expect(username.getByLabelText("Current password")).toHaveAccessibleDescription("The current password is wrong.");
    expect(username.getByLabelText("New username")).toHaveValue("admin2");
    expect(screen.getByRole("button", { name: /signed in as yasser/ })).toBeInTheDocument();
  });

  it("puts what the server says about a new username on that box", async () => {
    server({
      "PATCH /api/auth/account": () =>
        json(
          {
            code: "VALIDATION_ERROR",
            detail: "The request is not valid.",
            errors: [{ loc: ["body", "new_username"], message: "Usernames are 3 to 64 characters." }],
          },
          422,
        ),
    });
    renderApp("/settings");
    const username = await form("Username");
    await userEvent.type(username.getByLabelText("New username"), "ab");
    await userEvent.type(username.getByLabelText("Current password"), "correct horse battery");
    await userEvent.click(username.getByRole("button", { name: "Change username" }));
    expect(await username.findByText("Usernames are 3 to 64 characters.")).toBeInTheDocument();
  });

  it("changes the password, says how many other sign-ins ended, and clears the boxes", async () => {
    const { calls } = server();
    renderApp("/settings");
    const password = await form("Password");
    await userEvent.type(password.getByLabelText("Current password"), "old password here");
    await userEvent.type(password.getByLabelText("New password"), "a long unrelated phrase");
    expect(password.getByRole("meter", { name: "Password strength" })).toHaveAttribute("aria-valuetext", "Strong");
    await userEvent.type(password.getByLabelText("New password again"), "a long unrelated phrase");
    await userEvent.click(password.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("The password is changed. 1 other sign-in was ended.")).toBeInTheDocument();
    expect(calls).toEqual([
      { what: "change", body: { current_password: "old password here", new_password: "a long unrelated phrase" } },
    ]);
    expect(password.getByLabelText("New password")).toHaveValue("");
  });

  it("refuses two passwords that differ without asking the server, and shows the server's rule when it refuses", async () => {
    const { calls } = server({
      "PATCH /api/auth/account": () =>
        json(
          {
            code: "VALIDATION_ERROR",
            detail: "The request is not valid.",
            errors: [{ loc: ["body", "new_password"], message: "That password is too common." }],
          },
          422,
        ),
    });
    renderApp("/settings");
    const password = await form("Password");
    await userEvent.type(password.getByLabelText("Current password"), "old password here");
    await userEvent.type(password.getByLabelText("New password"), "one long phrase");
    await userEvent.type(password.getByLabelText("New password again"), "another phrase");
    await userEvent.click(password.getByRole("button", { name: "Change password" }));
    expect(await password.findByText("The two passwords are not the same.")).toBeInTheDocument();
    expect(calls).toEqual([]);
    await userEvent.clear(password.getByLabelText("New password again"));
    await userEvent.type(password.getByLabelText("New password again"), "one long phrase");
    await userEvent.click(password.getByRole("button", { name: "Change password" }));
    expect(await password.findByText("That password is too common.")).toBeInTheDocument();
  });

  it("ends another sign-in and the list shows it gone", async () => {
    const { calls } = server();
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("button", { name: "End the sign-in from 10.0.0.5" }));
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "End the sign-in from 10.0.0.5" })).not.toBeInTheDocument();
    });
    expect(calls).toEqual([{ what: "end s-other" }]);
  });

  it("signs this browser out when its own sign-in is ended", async () => {
    const { calls } = server();
    const { router } = renderApp("/settings");
    await userEvent.click(await screen.findByRole("button", { name: "Sign out of this browser" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
    expect(calls).toEqual([{ what: "end s-me" }]);
  });

  it("asks before signing out everywhere, and does nothing on Cancel", async () => {
    const { calls } = server();
    const { router } = renderApp("/settings");
    await userEvent.click(await screen.findByRole("button", { name: "Sign out everywhere" }));
    const dialog = await screen.findByRole("dialog", { name: "Sign out everywhere?" });
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(calls).toEqual([]);
    expect(router.state.location.pathname).toBe("/settings");
    // Focus is back on the button that opened it.
    expect(screen.getByRole("button", { name: "Sign out everywhere" })).toHaveFocus();
    await userEvent.click(screen.getByRole("button", { name: "Sign out everywhere" }));
    const again = await screen.findByRole("dialog", { name: "Sign out everywhere?" });
    await userEvent.click(within(again).getByRole("button", { name: "Sign out everywhere" }));
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(calls).toEqual([{ what: "end all" }]);
  });

  it("says when the sign-ins cannot be read", async () => {
    server({ "GET /api/auth/sessions": () => json({ code: "INTERNAL_ERROR", detail: "The database is busy." }, 500) });
    renderApp("/settings");
    expect(await screen.findByText("The database is busy.")).toBeInTheDocument();
  });
});

describe("the settings screen, profiles and paths", () => {
  it("lists each profile with its folder, read-only", async () => {
    server();
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("tab", { name: "Profiles and paths" }));
    const table = await screen.findByRole("table", { name: "Profiles and their folders" });
    expect(within(table).getByText("/home/me/.claude")).toBeInTheDocument();
    expect(within(table).getByText("/home/me/.codex")).toBeInTheDocument();
    expect(within(table).getByText("personal")).toBeInTheDocument();
    expect(within(table).getByText("1,234")).toBeInTheDocument();
    expect(within(table).queryByRole("button")).not.toBeInTheDocument();
    expect(within(screen.getByRole("tabpanel")).getByRole("link", { name: "Accounts" })).toHaveAttribute(
      "href",
      "/accounts",
    );
  });
});

describe("the settings screen, search index tab", () => {
  it("rebuilds the index, and says what that does not touch", async () => {
    let rebuilt = 0;
    server({
      "POST /api/system/index/rebuild": () => {
        rebuilt += 1;
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("tab", { name: "Search index" }));
    expect(await screen.findByText(/sign-in and your change history stay/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Rebuild the index" }));
    expect(await screen.findByText(/reading your sessions again/i)).toBeInTheDocument();
    expect(rebuilt).toBe(1);
  });

  it("says why when the index cannot be rebuilt", async () => {
    server({
      "POST /api/system/index/rebuild": () => json({ code: "INDEX_REBUILD_FAILED", detail: "The disk is full." }, 500),
    });
    renderApp("/settings");
    await userEvent.click(await screen.findByRole("tab", { name: "Search index" }));
    await userEvent.click(await screen.findByRole("button", { name: "Rebuild the index" }));
    expect(await screen.findByText("The disk is full.")).toBeInTheDocument();
  });
});
