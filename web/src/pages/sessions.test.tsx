import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ROW_HEIGHT } from "../components/sessions/sessions-table";
import { authStatus, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function row(index: number, extra: Record<string, unknown> = {}) {
  return {
    key: `k${String(index)}`,
    agent: "claude",
    agent_name: "Claude",
    profile_id: "claude:~/.claude",
    account_email: "me@example.com",
    account_name: null,
    title: `Session ${String(index)}`,
    cwd: "/work/tether",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-10T10:00:00Z",
    message_count: 12,
    size_bytes: 2048,
    est_tokens: null,
    models: ["claude-opus-5-5"],
    surfaces: ["cli"],
    started_in: "cli",
    archived: false,
    listed_in: [],
    history_profiles: [],
    live: false,
    ...extra,
  };
}

const FACETS = {
  agents: [
    { value: "claude", count: 8, name: "Claude" },
    { value: "codex", count: 2, name: "Codex" },
  ],
  accounts: [
    { value: "me@example.com", count: 7, name: null },
    { value: "claude:desktop/a1b2c3d4-0000/o1", count: 3, name: "Desktop account a1b2c3d4" },
  ],
  projects: [{ value: "/work/tether", count: 9, name: null }],
  models: [{ value: "claude-opus-5-5", count: 10, name: null }],
  newest: "2026-12-10T10:00:00Z",
  shared: 1,
};

interface Calls {
  lists: URLSearchParams[];
  facets: URLSearchParams[];
}

/** A signed-in server whose list is `list(params)` and records every list request. `facets` says what the
 * filters offer for the filters that are on. */
function server(
  list: (params: URLSearchParams) => Response | Promise<Response>,
  facets: (params: URLSearchParams) => unknown = () => FACETS,
): Calls {
  const calls: Calls = { lists: [], facets: [] };
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    "/api/sessions/facets": (request) => {
      const { searchParams } = new URL(request.url);
      calls.facets.push(searchParams);
      return json(facets(searchParams));
    },
    "/api/sessions": (request) => {
      const { searchParams } = new URL(request.url);
      calls.lists.push(searchParams);
      return list(searchParams);
    },
  });
  return calls;
}

/** A chip of the filter row by its label, and an entry of the menu it opens by the start of its name. */
const chip = (name: string) => screen.getByRole("button", { name });
const entry = (role: "menuitemcheckbox" | "menuitemradio" | "menuitem", name: string) =>
  screen.findByRole(role, { name: new RegExp(`^${name}`) });

const page = (items: unknown[], total = items.length, next: string | null = null) =>
  json({ items, total, next_cursor: next });

describe("the sessions screen", () => {
  it("says what is on this computer, and has the buttons to import and to select", async () => {
    server(() => page([row(1)]));
    renderApp("/");
    expect(await screen.findByRole("heading", { level: 1, name: "Sessions" })).toBeInTheDocument();
    expect(
      await screen.findByText("6 conversations from 2 agents and 3 profiles on this computer"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Import" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Select sessions" })).toBeEnabled();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("has the design's columns, in its order", async () => {
    server(() => page([row(1)]));
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((header) => header.textContent),
    ).toEqual(["Conversation", "Agent", "Account", "Project", "Tokens", "Updated"]);
  });

  it("lists sessions with what to know at a glance, each linking to its viewer", async () => {
    server(() =>
      page([
        row(1, { est_tokens: 88_000, preview: "The refresh-token test fails about one run in five.", live: true }),
        row(2, { title: null, cwd: null }),
      ]),
    );
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3); // the header and two sessions
    const first = within(nth(rows, 1));
    expect(first.getByRole("link", { name: "Session 1" })).toHaveAttribute("href", "/sessions/k1");
    expect(first.getByText("Claude")).toBeInTheDocument();
    expect(first.getByText("CLI")).toBeInTheDocument();
    expect(first.getByText("tether")).toHaveAttribute("title", "/work/tether");
    expect(first.getByText("me@example.com")).toBeInTheDocument();
    expect(first.getByText("88k")).toBeInTheDocument();
    expect(first.getByText("The refresh-token test fails about one run in five.")).toBeInTheDocument();
    expect(first.getByText("In use")).toHaveAttribute("title", "Changed in the last 20 seconds");
    const second = within(nth(rows, 2));
    expect(second.getByRole("link", { name: "Untitled session" })).toBeInTheDocument();
    expect(second.queryByText("In use")).not.toBeInTheDocument();
  });

  it("says when a session's history is shared by several profiles", async () => {
    server(() => page([row(1, { history_profiles: ["claude:~/.claude", "claude:~/.claude-work"] })]));
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });

    expect(within(table).getByText("2 profiles")).toHaveAttribute(
      "title",
      "One history, shared by ~/.claude and ~/.claude-work",
    );
  });

  it("puts the tag on and takes it off as sessions change, without loading the list again", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let keys = ["k1"];
    const lists = vi.fn(() => page([row(1), row(2)]));
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      "/api/sessions/facets": () => json(FACETS),
      "/api/sessions/in-use": () => json({ keys }),
      "/api/sessions": lists,
    });
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    const rowOf = (index: number) => within(nth(within(table).getAllByRole("row"), index));
    expect(await rowOf(1).findByText("In use")).toBeInTheDocument();
    expect(rowOf(2).queryByText("In use")).not.toBeInTheDocument();

    keys = ["k2"];
    await act(() => vi.advanceTimersByTimeAsync(5_500));
    expect(await rowOf(2).findByText("In use")).toBeInTheDocument();
    expect(rowOf(1).queryByText("In use")).not.toBeInTheDocument();
    expect(lists).toHaveBeenCalledTimes(1);
  });

  it("cuts a very long title with an ellipsis instead of widening the row", async () => {
    server(() => page([row(1, { title: "A".repeat(200) })]));
    renderApp("/");
    const link = await screen.findByRole("link", { name: "A".repeat(200) });
    expect(link).toHaveClass("truncate");
  });

  it("says how many are shown of how many, and that more load as you scroll", async () => {
    server(() =>
      page(
        Array.from({ length: 100 }, (_, i) => row(i)),
        10_000,
        "next",
      ),
    );
    renderApp("/");
    expect(await screen.findByText("Showing 100 of 10,000. Scroll to load more.")).toBeInTheDocument();
  });

  it("does not ask to scroll when everything is shown", async () => {
    server(() => page([row(1), row(2)]));
    renderApp("/");
    expect(await screen.findByText("Showing 2 of 2.")).toBeInTheDocument();
  });

  it("asks for newest first, 100 at a time, with no filters", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    const params = nth(calls.lists, 0);
    expect(Object.fromEntries(params)).toEqual({ sort: "updated", order: "desc", limit: "100" });
  });

  it("renders a window of 10,000 sessions, not all of them", async () => {
    server(() =>
      page(
        Array.from({ length: 100 }, (_, i) => row(i)),
        10_000,
        "next",
      ),
    );
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    expect(table).toHaveAttribute("aria-rowcount", "10001");
    const rendered = within(table).getAllByRole("row").length;
    expect(rendered).toBeGreaterThan(10);
    expect(rendered).toBeLessThan(40);
  });

  it("loads the next page by cursor when the end comes into view, once", async () => {
    const calls = server((params) =>
      params.get("cursor") === "c2"
        ? page(
            Array.from({ length: 5 }, (_, i) => row(100 + i)),
            105,
          )
        : page(
            Array.from({ length: 100 }, (_, i) => row(i)),
            105,
            "c2",
          ),
    );
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    const body = nth(within(table).getAllByRole("rowgroup"), 0);
    act(() => {
      body.scrollTop = 100 * ROW_HEIGHT;
      fireEvent.scroll(body);
    });
    await waitFor(() => {
      expect(calls.lists.map((params) => params.get("cursor"))).toEqual([null, "c2"]);
    });
    expect(await screen.findByRole("link", { name: "Session 104" })).toBeInTheDocument();
  });

  it("filters by the agent picked in its chip, in the address", async () => {
    const calls = server(() => page([row(1)]));
    const { router } = renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.click(chip("All agents"));
    const codex = await entry("menuitemcheckbox", "Codex");
    expect(codex).toHaveAttribute("aria-checked", "false");
    expect(codex).toHaveTextContent("2");
    await userEvent.click(codex);
    await waitFor(() => {
      expect(calls.lists.at(-1)?.getAll("agent")).toEqual(["codex"]);
    });
    expect(router.state.location.search).toMatchObject({ agent: ["codex"] });
    expect(await entry("menuitemcheckbox", "Codex")).toHaveAttribute("aria-checked", "true");
    await userEvent.keyboard("{Escape}");
    expect(chip("Codex")).toBeInTheDocument();
  });

  it("keeps the other filters when another chip is used", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.click(chip("All agents"));
    await userEvent.click(await entry("menuitemcheckbox", "Codex"));
    await userEvent.keyboard("{Escape}");
    await userEvent.click(chip("Any model"));
    await userEvent.click(await entry("menuitemcheckbox", "claude-opus-5-5"));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.getAll("model")).toEqual(["claude-opus-5-5"]);
    });
    expect(calls.lists.at(-1)?.getAll("agent")).toEqual(["codex"]);
  });

  it("filters by account and by project, naming the project by its folder", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.click(chip("Any account"));
    await userEvent.click(await entry("menuitemcheckbox", "me@example.com"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(calls.lists.at(-1)?.getAll("account")).toEqual(["me@example.com"]);
    });
    await userEvent.click(chip("Any project"));
    await userEvent.click(await entry("menuitemcheckbox", "tether"));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.getAll("project")).toEqual(["/work/tether"]);
    });
  });

  it("names an account that has no name of its own by its facet name, not by its id", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.click(chip("Any account"));
    await userEvent.click(await entry("menuitemcheckbox", "Desktop account a1b2c3d4"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(calls.lists.at(-1)?.getAll("account")).toEqual(["claude:desktop/a1b2c3d4-0000/o1"]);
    });
    expect(chip("Desktop account a1b2c3d4")).toBeInTheDocument();
  });

  it("offers in each filter only what fits the other filters, and keeps the heading about everything", async () => {
    const codex = {
      ...FACETS,
      accounts: [{ value: "work@example.com", count: 2, name: "Work" }],
      models: [],
      newest: null,
      shared: 0,
    };
    const calls = server(
      () => page([row(1)]),
      (params) => (params.has("agent") ? codex : FACETS),
    );
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    expect(chip("Shared with me")).toBeEnabled();
    await userEvent.click(chip("All agents"));
    await userEvent.click(await entry("menuitemcheckbox", "Codex"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(calls.facets.at(-1)?.getAll("agent")).toEqual(["codex"]);
    });
    await waitFor(() => {
      expect(chip("Shared with me")).toBeDisabled();
    });

    await userEvent.click(chip("Any account"));
    expect(await entry("menuitemcheckbox", "Work")).toBeInTheDocument();
    expect(screen.getAllByRole("menuitemcheckbox")).toHaveLength(1);
    await userEvent.keyboard("{Escape}");
    await userEvent.click(chip("Any model"));
    expect(await screen.findByText("Nothing fits the other filters")).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(chip("Any time"));
    expect(await entry("menuitemradio", "Any time")).toBeInTheDocument();
    expect(screen.getAllByRole("menuitemradio")).toHaveLength(1);
    expect(screen.getByText("6 conversations from 2 agents and 3 profiles on this computer")).toBeInTheDocument();
  });

  it("offers only the periods that reach a session", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(Date.parse("2026-12-31T15:00:00Z")); // the newest is 21 days old
    server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.click(chip("Any time"));
    await entry("menuitemradio", "Last 30 days");
    expect(screen.getAllByRole("menuitemradio").map((item) => item.textContent)).toEqual([
      "Any time",
      "Last 30 days",
      "Last 90 days",
    ]);
  });

  it("keeps a chosen value that no longer fits, by its name, so it can be taken off", async () => {
    server(
      () => page([]),
      (params) => (params.has("agent") ? { ...FACETS, accounts: [] } : FACETS),
    );
    renderApp(
      `/?agent=${encodeURIComponent('["codex"]')}&account=${encodeURIComponent('["claude:desktop/a1b2c3d4-0000/o1"]')}`,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Desktop account a1b2c3d4" }));
    expect(await entry("menuitemcheckbox", "Desktop account a1b2c3d4")).toHaveAttribute("aria-checked", "true");
  });

  it("opens a shared link with its filters on, even for values the facets do not list", async () => {
    vi.useFakeTimers({ toFake: ["Date"] }); // 30 days after the shared date it would be called "Last 30 days"
    vi.setSystemTime(Date.parse("2026-12-16T15:00:00Z"));
    const calls = server(() => page([row(1)]));
    renderApp(
      `/?agent=${encodeURIComponent('["claude"]')}&project=${encodeURIComponent('["/elsewhere"]')}&after=2026-12-01&sort=size&order=asc`,
    );
    await screen.findByRole("table", { name: "Sessions" });
    const params = nth(calls.lists, 0);
    expect(params.getAll("agent")).toEqual(["claude"]);
    expect(params.getAll("project")).toEqual(["/elsewhere"]);
    expect(params.get("after")).toBe("2026-12-01");
    expect(params.get("sort")).toBe("size");
    expect(params.get("order")).toBe("asc");
    expect(chip("elsewhere")).toBeInTheDocument();
    expect(chip("From Dec 1, 2026")).toBeInTheDocument();
    await userEvent.click(chip("elsewhere"));
    expect(await entry("menuitemcheckbox", "elsewhere")).toHaveAttribute("aria-checked", "true");
  });

  it("filters by a preset period, by the days before today", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(Date.parse("2026-12-16T15:00:00Z"));
    const calls = server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.click(chip("Any time"));
    await userEvent.click(await entry("menuitemradio", "Last 30 days"));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("after")).toBe("2026-11-16");
    });
    expect(chip("Last 30 days")).toBeInTheDocument();
  });

  it("filters by a range of dates from the custom range, and clears every filter", async () => {
    const calls = server(() => page([row(1)]));
    renderApp(`/?model=${encodeURIComponent('["claude-opus-5-5"]')}`);
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.click(chip("Any time"));
    await userEvent.click(await entry("menuitem", "Custom range"));
    const dialog = await screen.findByRole("dialog", { name: "Last active between" });
    fireEvent.change(within(dialog).getByLabelText("From"), { target: { value: "2026-11-01" } });
    fireEvent.change(within(dialog).getByLabelText("To"), { target: { value: "2026-11-30" } });
    await userEvent.click(within(dialog).getByRole("button", { name: "Apply" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("after")).toBe("2026-11-01");
    });
    expect(calls.lists.at(-1)?.get("before")).toBe("2026-11-30");
    expect(chip("Nov 1 – Nov 30, 2026")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.has("model")).toBe(false);
    });
    expect(calls.lists.at(-1)?.has("after")).toBe(false);
    expect(calls.lists.at(-1)?.has("before")).toBe(false);
    expect(screen.queryByRole("button", { name: "Clear filters" })).not.toBeInTheDocument();
  });

  it("sorts from the Conversation and Updated headers, flipping the order on a second click", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    expect(within(table).getByRole("columnheader", { name: "Updated" })).toHaveAttribute("aria-sort", "descending");
    await userEvent.click(within(table).getByRole("button", { name: "Conversation" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("sort")).toBe("title");
    });
    expect(calls.lists.at(-1)?.get("order")).toBe("asc");
    await userEvent.click(within(table).getByRole("button", { name: "Conversation" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("order")).toBe("desc");
    });
    expect(within(table).getByRole("columnheader", { name: "Conversation" })).toHaveAttribute(
      "aria-sort",
      "descending",
    );
    await userEvent.click(within(table).getByRole("button", { name: "Updated" }));
    // The list for this sort was loaded at the start and is kept, so it is not asked for again: the header says it.
    await waitFor(() => {
      expect(within(table).getByRole("columnheader", { name: "Updated" })).toHaveAttribute("aria-sort", "descending");
    });
  });

  it("says so when nothing matches the filters, and when there is nothing at all", async () => {
    server(() => page([]));
    const filtered = renderApp(`/?agent=${encodeURIComponent('["codex"]')}`);
    expect(await screen.findByText("No session matches these filters.")).toBeInTheDocument();
    filtered.unmount();
    renderApp("/");
    expect(await screen.findByText("No sessions have been found yet.")).toBeInTheDocument();
  });

  it("says what went wrong and tries again on request", async () => {
    let fail = true;
    const calls = server(() =>
      fail ? json({ code: "INTERNAL_ERROR", detail: "The index could not be read." }, 500) : page([row(1)]),
    );
    renderApp("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("The index could not be read.");
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByRole("table", { name: "Sessions" });
    expect(calls.lists.length).toBeGreaterThanOrEqual(2);
  });

  it("shows what needs attention in the screen's own column, above the title", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () =>
        json({ ...STATUS, warnings: [{ code: "adapter_failed", message: "Codex is off.", agent: "codex" }] }),
      "/api/sessions/facets": () => json(FACETS),
      "/api/sessions": () => page([row(1)]),
    });
    renderApp("/");
    const alerts = await screen.findByRole("region", { name: "Alerts" });
    const title = screen.getByRole("heading", { level: 1, name: "Sessions" });
    expect(alerts.compareDocumentPosition(title) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(alerts).toHaveTextContent("Codex: Codex is off.");
  });
});
