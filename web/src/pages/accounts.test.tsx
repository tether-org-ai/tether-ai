import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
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
  sessions: 1234,
  ...over,
});

function server(routes: Record<string, (request: Request) => Response | Promise<Response>> = {}) {
  const profiles = [
    account({}),
    account({
      id: "p-desktop",
      kind: "desktop-account",
      root: "/home/me/.config/Claude/claude-code-sessions/a1",
      title: "Me At Work",
      email: "me@work.example",
      display_name: "Me At Work",
      org_name: "Work Org",
      sessions: 3,
    }),
    account({
      id: "p-codex",
      agent: "codex",
      agent_name: "Codex",
      title: "Account2",
      root: "/home/me/.codex",
      agent_version: null,
      sessions: 0,
    }),
  ];
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "GET /api/accounts": () => json({ accounts: profiles }),
    ...routes,
  });
}

/** The row of a profile: its title (the account's name, or Account1...) names it. */
const row = (name: RegExp | string) => screen.findByRole("listitem", { name });

describe("the accounts screen", () => {
  it("titles a profile with its account's name, and the e-mail and organization go under it", async () => {
    server();
    renderApp("/accounts");
    const desktop = within(await row("Claude: Me At Work"));
    expect(desktop.getByText("Me At Work")).toBeInTheDocument();
    expect(desktop.getByText("me@work.example · Work Org")).toBeInTheDocument();
    expect(desktop.getByText("/home/me/.config/Claude/claude-code-sessions/a1")).toBeInTheDocument();
    expect(desktop.getByText("3 sessions")).toBeInTheDocument();
  });

  it("calls an account that has no name Account1, Account2, with its e-mail and organization under it", async () => {
    server({
      "GET /api/accounts": () =>
        json({
          accounts: [
            account({ id: "p-iris", title: "Account1", email: "iris@example.test", org_name: "Iris Org" }),
            account({ id: "p-codex", agent: "codex", agent_name: "Codex", title: "Account2", root: "/home/me/.codex" }),
          ],
        }),
    });
    renderApp("/accounts");
    const iris = within(await row("Claude: Account1"));
    expect(iris.getByText("iris@example.test · Iris Org")).toBeInTheDocument();
    const codex = within(await row("Codex: Account2"));
    expect(codex.getByText("No e-mail or organization on file")).toBeInTheDocument();
  });

  it("shows no label, no pencil and no box to type a name in", async () => {
    server();
    renderApp("/accounts");
    await row("Claude: Account1");
    expect(screen.queryByText("No label")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Rename/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("groups the profiles by agent, and by kind for an agent that has both", async () => {
    server();
    renderApp("/accounts");
    expect(await screen.findByRole("heading", { level: 2, name: /^Claude · CLI profiles/ })).toHaveTextContent(
      "version 2.1.339",
    );
    expect(screen.getByRole("heading", { level: 2, name: /^Claude · Desktop accounts/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: /^Codex/ })).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 2 })).toHaveLength(3);
  });

  it("says how many profiles there are, and that each is named by its own account", async () => {
    server();
    renderApp("/accounts");
    expect(
      await screen.findByText("3 profiles on this computer. Each is named by its own account."),
    ).toBeInTheDocument();
  });

  it("shows what may be done with each profile", async () => {
    server();
    renderApp("/accounts");
    const plain = within(await row("Claude: Account1"));
    expect(plain.getByText("1,234 sessions")).toBeInTheDocument();
    expect(plain.getByText("Read only for now")).toBeInTheDocument();
    expect(within(await row("Codex: Account2")).getByText("0 sessions")).toBeInTheDocument();
  });

  it("says Changes allowed for a profile Tether.ai may change", async () => {
    server({
      "GET /api/accounts": () => json({ accounts: [account({ writable: true, title: "Work" })] }),
    });
    renderApp("/accounts");
    expect(await screen.findByText("Changes allowed")).toBeInTheDocument();
    expect(screen.queryByText("Read only for now")).not.toBeInTheDocument();
  });

  it("has the Add a profile folder button of the design, disabled until release 2", async () => {
    server();
    renderApp("/accounts");
    const add = await screen.findByRole("button", { name: "Add a profile folder" });
    expect(add).toBeDisabled();
    expect(add).toHaveAttribute("title", "Comes in release 2");
  });

  it("is in the navigation rail", async () => {
    server();
    renderApp("/accounts");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Accounts" })).toHaveAttribute("aria-current", "page");
  });

  it("says when there are no profiles, and when they cannot be read", async () => {
    server({ "GET /api/accounts": () => json({ accounts: [] }) });
    const empty = renderApp("/accounts");
    expect(await screen.findByText(/No agent profiles were found/)).toBeInTheDocument();
    empty.unmount();
    server({ "GET /api/accounts": () => json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) });
    renderApp("/accounts");
    expect(await screen.findByRole("alert")).toHaveTextContent("The index is busy.");
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
