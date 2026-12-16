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

const card = (name: RegExp | string) => screen.findByRole("article", { name });

describe("the accounts screen", () => {
  it("shows one card per profile with its facts", async () => {
    server();
    renderApp("/accounts");
    const desktop = within(await card("Claude: work"));
    expect(desktop.getByText("Desktop account")).toBeInTheDocument();
    expect(desktop.getByText("me@work.example")).toBeInTheDocument();
    expect(desktop.getByText("Me At Work")).toBeInTheDocument();
    expect(desktop.getByText("/home/me/.config/Claude/claude-code-sessions/a1")).toBeInTheDocument();
    const plain = within(await card("Claude: /home/me/.claude"));
    expect(plain.getByText("No label")).toBeInTheDocument();
    expect(plain.getByText("1,234")).toBeInTheDocument();
    expect(plain.getByText("2.1.339")).toBeInTheDocument();
    expect(plain.getByText("Read-only")).toBeInTheDocument();
    expect(within(await card("Codex: /home/me/.codex")).getByText("unknown")).toBeInTheDocument();
  });

  it("is in the navigation rail", async () => {
    server();
    renderApp("/accounts");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Accounts" })).toHaveAttribute("aria-current", "page");
  });

  it("edits a label in place, saves it, and gives focus back to the button", async () => {
    const patches = server();
    renderApp("/accounts");
    const plain = within(await card("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: "Edit the label of /home/me/.claude" }));
    const box = plain.getByRole("textbox", { name: "Label" });
    expect(box).toHaveFocus();
    await userEvent.type(box, "personal{Enter}");
    await waitFor(() => {
      expect(patches).toEqual([{ label: "personal" }]);
    });
    const saved = within(await card("Claude: personal"));
    expect(saved.getByText("personal")).toBeInTheDocument();
    expect(saved.queryByRole("textbox")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(saved.getByRole("button", { name: "Edit the label of personal" })).toHaveFocus();
    });
  });

  it("removes the label when the box is emptied", async () => {
    const patches = server();
    renderApp("/accounts");
    const plain = within(await card("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: /Edit the label/ }));
    await userEvent.type(plain.getByRole("textbox", { name: "Label" }), "temp{Enter}");
    await card("Claude: temp");
    await userEvent.click(screen.getByRole("button", { name: "Edit the label of temp" }));
    await userEvent.clear(screen.getByRole("textbox", { name: "Label" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await card("Claude: /home/me/.claude");
    expect(patches).toEqual([{ label: "temp" }, { label: null }]);
  });

  it("leaves the label alone on Escape or Cancel, without asking the server", async () => {
    const patches = server();
    renderApp("/accounts");
    const plain = within(await card("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: /Edit the label/ }));
    await userEvent.type(plain.getByRole("textbox", { name: "Label" }), "nope{Escape}");
    expect(plain.queryByRole("textbox")).not.toBeInTheDocument();
    expect(plain.getByText("No label")).toBeInTheDocument();
    await userEvent.click(plain.getByRole("button", { name: /Edit the label/ }));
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
    const plain = within(await card("Claude: /home/me/.claude"));
    await userEvent.click(plain.getByRole("button", { name: /Edit the label/ }));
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
