import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GRACE_MS } from "../../lib/events";
import { FakeEventSource, latestStream } from "../../test-event-source";
import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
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
    signedIn({ ...STATUS, warnings: [{ code: "adapter_failed", message: "Off.", agent: "claude" }] });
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
        { code: "adapter_failed", message: "The adapter is off.", agent: "claude" },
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
    expect(alerts).toHaveTextContent("Claude: The adapter is off.");
    expect(alerts).toHaveTextContent("File watching failed");
  });

  it("offers to rebuild the index when it is damaged, and asks for the status again", async () => {
    let rebuilt = 0;
    const damaged = { code: "index_damaged", message: "The last scan failed: the index is damaged.", agent: null };
    const watching = { code: "watcher_degraded", message: "File watching failed.", agent: null };
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json({ ...STATUS, warnings: rebuilt > 0 ? [] : [damaged, watching] }),
      ...EMPTY_SESSIONS,
      "POST /api/system/index/rebuild": () => {
        rebuilt += 1;
        return new Response(null, { status: 204 });
      },
    });
    renderApp("/");
    const alerts = await screen.findByRole("region", { name: "Alerts" });
    // One button for both notices: they have the same cause.
    await userEvent.click(within(alerts).getByRole("button", { name: "Rebuild the index" }));
    expect(await screen.findByText(/reading your sessions again/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: "Alerts" })).not.toBeInTheDocument();
    });
    expect(rebuilt).toBe(1);
  });

  it("says why when the index cannot be rebuilt", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () =>
        json({ ...STATUS, warnings: [{ code: "index_damaged", message: "Damaged.", agent: null }] }),
      ...EMPTY_SESSIONS,
      "POST /api/system/index/rebuild": () => json({ code: "INDEX_REBUILD_FAILED", detail: "The disk is full." }, 500),
    });
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Rebuild the index" }));
    expect(await screen.findByText("The disk is full.")).toBeInTheDocument();
  });

  it("does not offer it for anything else: a rebuild does not help when the index is sound", async () => {
    signedIn({
      ...STATUS,
      warnings: [
        { code: "scan_crashed", message: "The last scan failed: the disk is full.", agent: null },
        { code: "watcher_degraded", message: "File watching failed.", agent: null },
      ],
    });
    renderApp("/");
    const alerts = await screen.findByRole("region", { name: "Alerts" });
    expect(within(alerts).queryByRole("button")).not.toBeInTheDocument();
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
  newest: null,
  shared: 0,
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
  it("lists the six screens in the design's order, two of them in beta, and Settings is not one of them", async () => {
    signedIn();
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const screens = ["Sessions", "Search", "Skills Beta", "MCP servers Beta", "Accounts", "History"];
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

  it("does not say the index is up to date when the last scan failed", async () => {
    const scan = { running: false, started_at: null, finished_at: null, sessions_read: 0, failures: 0 };
    withAgents({ ...STATUS, index: { ...STATUS.index, scan: { ...scan, error: "the index is damaged" } } });
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(await within(nav).findByText("Index not up to date")).toBeInTheDocument();
    expect(within(nav).queryByText("Index up to date")).not.toBeInTheDocument();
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
    expect(within(nav).getByRole("link", { name: "Skills Beta" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Sessions" })).not.toHaveAttribute("aria-current");
  });
});

describe("hiding the sidebar", () => {
  it("leaves only the button that brings it back, which keeps the focus", async () => {
    withAgents();
    renderApp("/");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    await within(nav).findByRole("list", { name: "Agents" });
    await userEvent.click(within(nav).getByRole("button", { name: "Hide sidebar" }));

    expect(within(nav).queryAllByRole("link")).toEqual([]);
    expect(within(nav).queryByText("Index up to date")).not.toBeInTheDocument();
    const show = within(nav).getByRole("button", { name: "Show sidebar" });
    expect(show).toHaveFocus();
    expect(screen.getByRole("heading", { name: "Sessions" })).toBeInTheDocument();

    await userEvent.click(show);
    expect(within(nav).getByRole("link", { name: "Sessions" })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: "Hide sidebar" })).toHaveFocus();
  });

  it("is remembered the next time the app is opened, on any screen", async () => {
    withAgents();
    const first = renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Hide sidebar" }));
    first.unmount();

    renderApp("/history");
    await userEvent.click(await screen.findByRole("button", { name: "Show sidebar" }));
    expect(screen.getByRole("link", { name: "History" })).toBeInTheDocument();
  });

  it("still works in a browser that refuses to store anything", async () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("refused");
      },
      setItem: () => {
        throw new Error("refused");
      },
      clear: () => undefined,
    });
    withAgents();
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Hide sidebar" }));
    expect(screen.getByRole("button", { name: "Show sidebar" })).toBeInTheDocument();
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
