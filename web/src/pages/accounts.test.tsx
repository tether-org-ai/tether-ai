import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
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
  org_name: null,
  account_uuid: null,
  org_uuid: null,
  agent_version: "2.1.339",
  writable: false,
  sessions: 1234,
  ...over,
});

/** The server, with profiles it keeps in memory so a label saved shows in the next list. */
function server(routes: Record<string, (request: Request) => Response | Promise<Response>> = {}) {
  const profiles = [
    account({}),
    account({
      id: "p-desktop",
      kind: "desktop-account",
      root: "/home/me/.config/Claude/claude-code-sessions/a1",
      label: "work",
      email: "me@work.example",
      display_name: "Me At Work",
      org_name: "Work Org",
      sessions: 3,
    }),
    account({
      id: "p-codex",
      agent: "codex",
      agent_name: "Codex",
      root: "/home/me/.codex",
      agent_version: null,
      sessions: 0,
    }),
  ];
  const patches: unknown[] = [];
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "GET /api/accounts": () => json({ accounts: profiles }),
    "PATCH /api/accounts/p-claude": async (request) => {
      const body = (await request.json()) as { label: string | null };
      patches.push(body);
      const mine = nth(profiles, 0);
      mine.label = body.label;
      return json(mine);
    },
    ...routes,
  });
  return patches;
}

/** The row of a profile: its label (or what stands in for it) names it. */
const row = (name: RegExp | string) => screen.findByRole("listitem", { name });

describe("the accounts screen", () => {
  it("names a Desktop account with no name on file the way the sessions list does", async () => {
    server({
      "GET /api/accounts": () =>
        json({
          accounts: [
            account({
              id: "p-nameless",
              kind: "desktop-account",
              root: "/home/me/.config/Claude/claude-code-sessions/77ab51ba",
              account_uuid: "77ab51ba-70a8-410f-a2c8-16c10b538c7d",
            }),
          ],
        }),
    });
    renderApp("/accounts");
    const nameless = await row("Claude: Desktop account 77ab51ba");
    expect(within(nameless).getByText("No account name on file · 77ab51ba")).toBeInTheDocument();
  });

  it("does not call a config folder with no name on file a Desktop account", async () => {
    server({
      "GET /api/accounts": () =>
        json({
          accounts: [
            account({
              id: "p-codex",
              agent: "codex",
              agent_name: "Codex",
              root: "/home/me/.codex",
              account_uuid: "2de12aab-70a8-410f-a2c8-16c10b538c7d",
            }),
          ],
        }),
    });
    renderApp("/accounts");
    expect(await row("Codex: Account 2de12aab")).toBeInTheDocument();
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

  it("says how many profiles there are, and that labels stay on this computer", async () => {
    server();
    renderApp("/accounts");
    expect(
      await screen.findByText("3 profiles on this computer. Labels are yours; they are only stored here."),
    ).toBeInTheDocument();
  });

  it("shows each profile as a row with its label, who it is, its folder, its sessions and what may be done", async () => {
    server();
    renderApp("/accounts");
    const desktop = within(await row("Claude: work"));
    expect(desktop.getByText("work")).toBeInTheDocument();
    expect(desktop.getByText("Me At Work · me@work.example · Work Org")).toBeInTheDocument();
    expect(desktop.getByText("/home/me/.config/Claude/claude-code-sessions/a1")).toBeInTheDocument();
    expect(desktop.getByText("3 sessions")).toBeInTheDocument();
    const plain = within(await row("Claude: /home/me/.claude"));
    expect(plain.getByText("No label")).toBeInTheDocument();
    expect(plain.getByText("No account name on file")).toBeInTheDocument();
    expect(plain.getByText("1,234 sessions")).toBeInTheDocument();
    expect(plain.getByText("Read only for now")).toBeInTheDocument();
    expect(within(await row("Codex: /home/me/.codex")).getByText("0 sessions")).toBeInTheDocument();
  });

  it("shows the name, e-mail and organization of an account that has them, and the id of one that has none", async () => {
    server({
      "GET /api/accounts": () =>
        json({
          accounts: [
            account({ id: "p-email", label: "IRIS", email: "iris@example.test", org_name: "Iris Org" }),
            account({
              id: "p-codex",
              agent: "codex",
              agent_name: "Codex",
              root: "/home/me/.codex",
              email: "dev@example.test",
              display_name: "Dev Person",
            }),
            account({ id: "p-id", root: "/home/me/.claude-x", account_uuid: "d0be69ba-6479-42c8-9127-149d71154ad5" }),
          ],
        }),
    });
    renderApp("/accounts");
    expect(within(await row("Claude: IRIS")).getByText("iris@example.test · Iris Org")).toBeInTheDocument();
    expect(within(await row(/^Codex:/)).getByText("Dev Person · dev@example.test")).toBeInTheDocument();
    expect(
      within(await row(/claude-x|Account d0be69ba/)).getByText("No account name on file · d0be69ba"),
    ).toBeInTheDocument();
  });

  it("says Changes allowed for a profile Tether.ai may change", async () => {
    server({
      "GET /api/accounts": () => json({ accounts: [account({ writable: true, label: "work" })] }),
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

  it("renames in place with the pencil, saves with Enter, and gives focus back to the pencil", async () => {
    const patches = server();
    renderApp("/accounts");
    const plain = within(await row("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: "Rename /home/me/.claude" }));
    const box = plain.getByRole("textbox", { name: "Label" });
    expect(box).toHaveFocus();
    await userEvent.type(box, "personal{Enter}");
    await waitFor(() => {
      expect(patches).toEqual([{ label: "personal" }]);
    });
    const saved = within(await row("Claude: personal"));
    expect(saved.getByText("personal")).toBeInTheDocument();
    expect(saved.queryByRole("textbox")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(saved.getByRole("button", { name: "Rename personal" })).toHaveFocus();
    });
  });

  it("removes the label when the box is emptied", async () => {
    const patches = server();
    renderApp("/accounts");
    const plain = within(await row("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: /Rename/ }));
    await userEvent.type(plain.getByRole("textbox", { name: "Label" }), "temp{Enter}");
    await row("Claude: temp");
    await userEvent.click(screen.getByRole("button", { name: "Rename temp" }));
    await userEvent.clear(screen.getByRole("textbox", { name: "Label" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await row("Claude: /home/me/.claude");
    expect(patches).toEqual([{ label: "temp" }, { label: null }]);
  });

  it("leaves the label alone on Escape or Cancel, without asking the server", async () => {
    const patches = server();
    renderApp("/accounts");
    const plain = within(await row("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: /Rename/ }));
    await userEvent.type(plain.getByRole("textbox", { name: "Label" }), "nope{Escape}");
    expect(plain.queryByRole("textbox")).not.toBeInTheDocument();
    expect(plain.getByText("No label")).toBeInTheDocument();
    await userEvent.click(plain.getByRole("button", { name: /Rename/ }));
    expect(plain.getByRole("textbox", { name: "Label" })).toHaveValue("");
    await userEvent.click(plain.getByRole("button", { name: "Cancel" }));
    expect(plain.queryByRole("textbox")).not.toBeInTheDocument();
    expect(patches).toEqual([]);
  });

  it("stays in the box and says why when the label cannot be saved", async () => {
    server({
      "PATCH /api/accounts/p-claude": () =>
        json({ code: "CONFIG_UNWRITABLE", detail: "config.toml cannot be written." }, 500),
    });
    renderApp("/accounts");
    const plain = within(await row("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: /Rename/ }));
    await userEvent.type(plain.getByRole("textbox", { name: "Label" }), "x{Enter}");
    expect(await plain.findByText("config.toml cannot be written.")).toBeInTheDocument();
    expect(plain.getByRole("textbox", { name: "Label" })).toHaveValue("x");
    expect(plain.getByRole("button", { name: "Save" })).toBeEnabled();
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
