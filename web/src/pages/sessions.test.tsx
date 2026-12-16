import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

function row(index: number, extra: Record<string, unknown> = {}) {
  return {
    key: `k${String(index)}`,
    agent: "claude",
    agent_name: "Claude",
    profile_id: "claude:~/.claude",
    profile_label: null,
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
    live: false,
    ...extra,
  };
}

const FACETS = {
  agents: [
    { value: "claude", count: 8, name: "Claude" },
    { value: "codex", count: 2, name: "Codex" },
  ],
  accounts: [{ value: "me@example.com", count: 10, name: null }],
  projects: [{ value: "/work/tether", count: 9, name: null }],
  models: [{ value: "claude-opus-5-5", count: 10, name: null }],
};

interface Calls {
  lists: URLSearchParams[];
}

/** A signed-in server whose list is `list(params)` and records every list request. */
function server(list: (params: URLSearchParams) => Response | Promise<Response>): Calls {
  const calls: Calls = { lists: [] };
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    "/api/sessions/facets": () => json(FACETS),
    "/api/sessions": (request) => {
      const { searchParams } = new URL(request.url);
      calls.lists.push(searchParams);
      return list(searchParams);
    },
  });
  return calls;
}

/** A checkbox of the filter panel by the start of its name: the count is part of the name, after the value. */
const box = (scope: HTMLElement, name: string) => within(scope).getByRole("checkbox", { name: new RegExp(`^${name}`) });

const page = (items: unknown[], total = items.length, next: string | null = null) =>
  json({ items, total, next_cursor: next });

describe("the sessions screen", () => {
  it("lists sessions with what to know at a glance, each linking to its viewer", async () => {
    server(() =>
      page([row(1, { message_count: 1234, size_bytes: 5 * 1024 * 1024 }), row(2, { title: null, cwd: null })]),
    );
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3); // the header and two sessions
    const first = within(nth(rows, 1));
    expect(first.getByRole("link", { name: "Session 1" })).toHaveAttribute("href", "/sessions/k1");
    expect(first.getByText("Claude")).toBeInTheDocument();
    expect(first.getByText("tether")).toHaveAttribute("title", "/work/tether");
    expect(first.getByText("me@example.com")).toBeInTheDocument();
    expect(first.getByText("1,234")).toBeInTheDocument();
    expect(first.getByText("5.0 MB")).toBeInTheDocument();
    expect(within(nth(rows, 2)).getByRole("link", { name: "Untitled session" })).toBeInTheDocument();
    expect(screen.getByText("2 sessions")).toBeInTheDocument();
  });

  it("asks for newest first, 100 at a time, with no filters", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    const params = nth(calls.lists, 0);
    expect(Object.fromEntries(params)).toEqual({ sort: "updated", order: "desc", limit: "100" });
  });

  it("renders a window of 10,000 sessions, not all of them, and says how many there are", async () => {
    server(() =>
      page(
        Array.from({ length: 100 }, (_, i) => row(i)),
        10_000,
        "next",
      ),
    );
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    expect(screen.getByText("10,000 sessions")).toBeInTheDocument();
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
      body.scrollTop = 100 * 44;
      fireEvent.scroll(body);
    });
    await waitFor(() => {
      expect(calls.lists.map((params) => params.get("cursor"))).toEqual([null, "c2"]);
    });
    expect(await screen.findByRole("link", { name: "Session 104" })).toBeInTheDocument();
  });

  it("shows the facets with counts, and filters by the ones ticked, in the address", async () => {
    const calls = server(() => page([row(1)]));
    const { router } = renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    const filters = screen.getByRole("complementary", { name: "Filters" });
    await within(filters).findByRole("checkbox", { name: /^Codex/ });
    expect(box(filters, "Codex")).not.toBeChecked();
    expect(within(filters).getByText("8")).toBeInTheDocument();
    await userEvent.click(box(filters, "Codex"));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.getAll("agent")).toEqual(["codex"]);
    });
    expect(router.state.location.search).toMatchObject({ agent: ["codex"] });
    expect(box(filters, "Codex")).toBeChecked();
    expect(screen.getByRole("heading", { name: "Filters (1)" })).toBeInTheDocument();
    await userEvent.click(box(filters, "claude-opus-5-5"));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.getAll("model")).toEqual(["claude-opus-5-5"]);
    });
    expect(calls.lists.at(-1)?.getAll("agent")).toEqual(["codex"]);
  });

  it("opens a shared link with its filters on, even for values the facets do not list", async () => {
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
    const filters = screen.getByRole("complementary", { name: "Filters" });
    await within(filters).findByRole("checkbox", { name: /^elsewhere/ });
    expect(box(filters, "elsewhere")).toBeChecked();
    expect(within(filters).getByLabelText("From")).toHaveValue("2026-12-01");
  });

  it("filters by dates, and clears every filter", async () => {
    const calls = server(() => page([row(1)]));
    renderApp(`/?model=${encodeURIComponent('["claude-opus-5-5"]')}`);
    await screen.findByRole("table", { name: "Sessions" });
    const filters = screen.getByRole("complementary", { name: "Filters" });
    fireEvent.change(within(filters).getByLabelText("From"), { target: { value: "2026-11-01" } });
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("after")).toBe("2026-11-01");
    });
    fireEvent.change(within(filters).getByLabelText("To"), { target: { value: "2026-11-30" } });
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("before")).toBe("2026-11-30");
    });
    expect(calls.lists.at(-1)?.get("after")).toBe("2026-11-01");
    await userEvent.click(within(filters).getByRole("button", { name: "Clear" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.has("model")).toBe(false);
    });
    expect(calls.lists.at(-1)?.has("after")).toBe(false);
    expect(within(filters).getByRole("button", { name: "Clear" })).toBeDisabled();
  });

  it("sorts from the column headers, flipping the order on a second click", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    const table = await screen.findByRole("table", { name: "Sessions" });
    expect(within(table).getByRole("columnheader", { name: "Updated" })).toHaveAttribute("aria-sort", "descending");
    await userEvent.click(within(table).getByRole("button", { name: "Messages" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("sort")).toBe("messages");
    });
    expect(calls.lists.at(-1)?.get("order")).toBe("desc");
    await userEvent.click(within(table).getByRole("button", { name: "Messages" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("order")).toBe("asc");
    });
    expect(within(table).getByRole("columnheader", { name: "Messages" })).toHaveAttribute("aria-sort", "ascending");
    await userEvent.click(within(table).getByRole("button", { name: "Title" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("sort")).toBe("title");
    });
    expect(calls.lists.at(-1)?.get("order")).toBe("asc");
  });

  it("sorts from the menu, including by creation date, and flips the direction", async () => {
    const calls = server(() => page([row(1)]));
    renderApp("/");
    await screen.findByRole("table", { name: "Sessions" });
    await userEvent.selectOptions(screen.getByLabelText("Sort by"), "created");
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("sort")).toBe("created");
    });
    await userEvent.click(screen.getByRole("button", { name: "Descending" }));
    await waitFor(() => {
      expect(calls.lists.at(-1)?.get("order")).toBe("asc");
    });
    expect(screen.getByRole("button", { name: "Ascending" })).toBeInTheDocument();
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
});
