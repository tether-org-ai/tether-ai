import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GRACE_MS } from "../../lib/events";
import { FakeEventSource, latestStream } from "../../test-event-source";
import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

function signedIn(status: object = STATUS) {
  return stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(status),
    ...EMPTY_SESSIONS,
  });
}

describe("the shell", () => {
  it("has a main navigation, the account menu and the screen", async () => {
    signedIn();
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Sessions" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("button", { name: /signed in as yasser/ })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Sessions" })).toBeInTheDocument();
    expect(screen.queryByText("Read-only")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Alerts" })).not.toBeInTheDocument();
  });

  it("shows each agent's mark beside its warnings", async () => {
    signedIn({ ...STATUS, warnings: [{ code: "version_untested", message: "Untested.", agent: "claude" }] });
    renderApp("/");
    const alerts = await screen.findByRole("region", { name: "Alerts" });
    expect(alerts.querySelector('[data-agent="claude"] img')).not.toBeNull();
  });

  it("opens one event stream for the tab, and says when events stop arriving", async () => {
    signedIn();
    renderApp("/");
    await screen.findByRole("navigation", { name: "Main" });
    expect(FakeEventSource.instances).toHaveLength(1);
    act(() => {
      latestStream().emit("ready");
    });
    expect(screen.queryByRole("region", { name: "Alerts" })).not.toBeInTheDocument();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    act(() => {
      latestStream().fail();
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(GRACE_MS);
    });
    expect(await screen.findByRole("region", { name: "Alerts" })).toHaveTextContent("Live updates are not arriving");
    act(() => {
      latestStream().emit("ready");
    });
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: "Alerts" })).not.toBeInTheDocument();
    });
    vi.useRealTimers();
  });

  it("shows the read-only badge when the server is read-only", async () => {
    signedIn({ ...STATUS, read_only: true });
    renderApp("/");
    expect(await screen.findByText("Read-only")).toBeInTheDocument();
  });

  it("lists what needs attention, with the agent's name", async () => {
    signedIn({
      ...STATUS,
      warnings: [
        { code: "version_untested", message: "Version 9.9.9 has not been tested.", agent: "claude" },
        {
          code: "watcher_degraded",
          message: "File watching failed; the index is refreshed on a timer instead.",
          agent: null,
        },
      ],
    });
    renderApp("/");
    const alerts = await screen.findByRole("region", { name: "Alerts" });
    expect(within(alerts).getAllByRole("listitem")).toHaveLength(2);
    expect(alerts).toHaveTextContent("Claude: Version 9.9.9 has not been tested.");
    expect(alerts).toHaveTextContent("File watching failed");
  });

  it("says when the status cannot be read", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => new Response("", { status: 502 }),
      ...EMPTY_SESSIONS,
    });
    renderApp("/");
    expect(await screen.findByRole("region", { name: "Alerts" })).toHaveTextContent(/could not be read/);
  });

  it("signs out: ends the session, forgets what was loaded and shows the sign-in screen", async () => {
    let out = false;
    const fetchMock = stubApi({
      "/api/auth/status": () => (out ? authStatus(false, null) : authStatus(false, "yasser")),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
      "POST /api/auth/logout": () => {
        out = true;
        return new Response(null, { status: 204 });
      },
    });
    const { router, queryClient } = renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: /signed in as yasser/ }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Sign out" }));
    await screen.findByRole("heading", { name: "Sign in" });
    expect(router.state.location.pathname).toBe("/login");
    expect(
      fetchMock.mock.calls.some(
        ([r]) => (r as Request).method === "POST" && (r as Request).url.endsWith("/api/auth/logout"),
      ),
    ).toBe(true);
    expect(queryClient.getQueryData(["system", "status"])).toBeUndefined();
  });

  it("stays signed in and says so when signing out fails", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
      "POST /api/auth/logout": () => json({ code: "INTERNAL_ERROR", detail: "Could not end the session." }, 500),
    });
    const { router } = renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: /signed in as yasser/ }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Sign out" }));
    expect(await screen.findByText("Could not end the session.")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/");
  });

  it("goes to the sign-in screen when a request is refused because the sign-in ended", async () => {
    let ended = false;
    stubApi({
      "/api/auth/status": () => (ended ? authStatus(false, null) : authStatus(false, "yasser")),
      "/api/system/status": () =>
        ended ? json({ code: "UNAUTHENTICATED", detail: "Sign in first." }, 401) : json(STATUS),
      ...EMPTY_SESSIONS,
    });
    const { router, queryClient } = renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await waitFor(() => {
      expect(queryClient.getQueryData(["system", "status"])).toBeDefined();
    });
    ended = true;
    await queryClient.invalidateQueries({ queryKey: ["system", "status"] });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/login");
    });
    await screen.findByRole("heading", { name: "Sign in" });
  });
});

const FACETS = {
  agents: [
    { value: "claude", count: 910 },
    { value: "codex", count: 374 },
    { value: "cursor", count: 0 },
    { value: "copilot-cli", count: 14 },
  ],
  accounts: [],
  projects: [],
  models: [],
};

function withAgents(status: object = STATUS) {
  return stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(status),
    "/api/sessions": () => json({ items: [], total: 0, next_cursor: null }),
    "/api/sessions/facets": () => json(FACETS),
  });
}

describe("the rail", () => {
  it("lists the six screens in the design's order, and Settings is not one of them", async () => {
    signedIn();
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const screens = ["Sessions", "Search", "Skills", "MCP servers", "Accounts", "History"];
    const links = within(nav)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(links.slice(1, 7)).toEqual(screens);
    expect(within(nav).queryByRole("link", { name: "Settings" })).not.toBeInTheDocument();
  });

  it("lists the agents that have sessions, each with its count, in the order the API gives", async () => {
    withAgents();
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const list = await within(nav).findByRole("list", { name: "Agents" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual(["Claude910", "Codex374", "Copilot CLI14"]);
    expect(within(list).getByRole("link", { name: /Claude/ })).toHaveAttribute(
      "href",
      expect.stringContaining("agent=%5B%22claude%22%5D"),
    );
  });

  it("says the index is up to date, and when it last changed", async () => {
    const twoMinutesAgo = new Date(Date.now() - 2 * 60_000).toISOString();
    withAgents({ ...STATUS, index: { ...STATUS.index, last_change: twoMinutesAgo } });
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const footer = await within(nav).findByText("Index up to date");
    expect(footer.parentElement).toHaveTextContent("Last change 2 minutes ago");
  });

  it("says it is indexing while a scan runs, and has nothing to say about a change before there is one", async () => {
    const scan = { running: true, started_at: null, finished_at: null, sessions_read: 3, failures: 0, error: null };
    withAgents({ ...STATUS, index: { ...STATUS.index, last_change: null, scan } });
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(await within(nav).findByText("Indexing…")).toBeInTheDocument();
    expect(within(nav).queryByText(/Last change/)).not.toBeInTheDocument();
  });

  it("marks the screen you are on, also on a screen inside it", async () => {
    withAgents();
    renderApp("/skills/frontend-design");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Skills" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Sessions" })).not.toHaveAttribute("aria-current");
  });
});

describe("the account menu", () => {
  it("has Settings and Sign out, and Settings opens the settings screen", async () => {
    signedIn();
    const { router } = renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: /signed in as yasser/ }));
    expect(await screen.findByRole("menuitem", { name: "Sign out" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("menuitem", { name: "Settings" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/settings");
    });
  });
});
