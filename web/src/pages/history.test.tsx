import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

const CHANGE = {
  id: "01KC0000000000000000000001",
  kind: "rename",
  title: "Rename a session",
  status: "applied",
  started_at: "2026-12-17T12:00:00Z",
  finished_at: "2026-12-17T12:00:01Z",
  undo_of: null,
  undoable: true,
  error: null,
  paths: ["/home/me/.claude/projects/p/s.jsonl", "/home/me/.claude/history.jsonl"],
};

function open(operations: unknown[] = []) {
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    "/api/operations": () => json({ operations }),
    ...EMPTY_SESSIONS,
  });
  renderApp("/history");
}

describe("the history screen", () => {
  it("has the title and the sentence about the copies kept for 30 days", async () => {
    open();
    expect(await screen.findByRole("heading", { level: 1, name: "History" })).toBeInTheDocument();
    expect(
      screen.getByText(
        "Every change tether.ai made. A copy of each file is kept, so any change can be undone for 30 days.",
      ),
    ).toBeInTheDocument();
  });

  it("has the two tabs, All changes selected", async () => {
    open();
    const tabs = within(await screen.findByRole("tablist", { name: "Filter history" }));
    expect(tabs.getByRole("tab", { name: "All changes" })).toHaveAttribute("aria-selected", "true");
    expect(tabs.getByRole("tab", { name: "Deleted items" })).toHaveAttribute("aria-selected", "false");
  });

  it("has the table's columns and, when nothing has been changed, one empty row", async () => {
    open();
    const table = await screen.findByRole("table", { name: "All changes" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((header) => header.textContent),
    ).toEqual(["When", "Change", "Where", "Result", "Actions"]);
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("Nothing has been changed yet. Changes Tether.ai makes will show here.");
  });

  it("lists the changes with how they ended and an Undo for those that can be undone", async () => {
    open([CHANGE, { ...CHANGE, id: "02", title: "Delete a session", status: "undone", undoable: false }]);
    const table = await screen.findByRole("table", { name: "All changes" });
    await within(table).findByText("Rename a session");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent("Rename a session");
    expect(rows[1]).toHaveTextContent("/home/me/.claude/projects/p/s.jsonl and 1 more");
    expect(rows[1]).toHaveTextContent("Done");
    expect(
      within(within(table).getByRole("row", { name: /Rename a session/ })).getByRole("button", { name: "Undo" }),
    ).toBeInTheDocument();
    expect(rows[2]).toHaveTextContent("Undone");
    expect(
      within(within(table).getByRole("row", { name: /Delete a session/ })).queryByRole("button", { name: "Undo" }),
    ).not.toBeInTheDocument();
  });

  it("asks before it undoes, then undoes and says so", async () => {
    let calls = 0;
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      "GET /api/operations": () =>
        json({ operations: calls > 0 ? [{ ...CHANGE, status: "undone", undoable: false }] : [CHANGE] }),
      "POST /api/operations/01KC0000000000000000000001/undo": () => {
        calls += 1;
        return json({ job_id: "j1" }, 202);
      },
      "/api/jobs/j1": () =>
        json({ id: "j1", status: "done", result: { operation_id: "03" }, error: null, error_code: null }),
      ...EMPTY_SESSIONS,
    });
    renderApp("/history");
    await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
    const dialog = await screen.findByRole("dialog", { name: "Undo this change?" });
    expect(within(dialog).getByText("/home/me/.claude/history.jsonl")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("Undone: Rename a session")).toBeInTheDocument();
    expect(await screen.findByText("Undone")).toBeInTheDocument();
  });

  it("names the files that changed since and offers to undo anyway", async () => {
    const bodies: unknown[] = [];
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      "/api/operations": () => json({ operations: [CHANGE] }),
      "POST /api/operations/01KC0000000000000000000001/undo": async (request) => {
        const body = (await request.json()) as { force: boolean };
        bodies.push(body);
        return body.force
          ? json({ job_id: "j1" }, 202)
          : json(
              {
                title: "A file changed",
                status: 409,
                code: "HASH_CONFLICT",
                detail: "These files changed since the change was made.",
                errors: [{ path: "/home/me/.claude/history.jsonl" }],
              },
              409,
              { "content-type": "application/problem+json" },
            );
      },
      "/api/jobs/j1": () => json({ id: "j1", status: "done", result: {}, error: null, error_code: null }),
      ...EMPTY_SESSIONS,
    });
    renderApp("/history");
    await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Undo" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("These files changed after the change was made");
    expect(within(dialog).getAllByText("/home/me/.claude/history.jsonl")).toHaveLength(2);
    await userEvent.click(within(dialog).getByRole("button", { name: "Undo anyway" }));
    expect(await screen.findByText("Undone: Rename a session")).toBeInTheDocument();
    expect(bodies).toEqual([{ force: false }, { force: true }]);
  });

  it("lists deleted sessions on the other tab with Restore", async () => {
    open([
      { ...CHANGE, id: "d1", kind: "delete", title: "Delete “Fix the login bug”" },
      { ...CHANGE, id: "r1", kind: "rename", title: "Rename a session" },
    ]);
    await userEvent.click(await screen.findByRole("tab", { name: "Deleted items" }));
    const table = await screen.findByRole("table", { name: "Deleted items" });
    const rows = await within(table).findAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("Delete “Fix the login bug”");
    expect(within(table).getByRole("button", { name: "Restore" })).toBeInTheDocument();
    expect(within(table).queryByText("Rename a session")).not.toBeInTheDocument();
  });

  it("shows the deleted items on the other tab, empty too", async () => {
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "Deleted items" }));
    const table = await screen.findByRole("table", { name: "Deleted items" });
    expect(within(table).getByText(/Nothing has been deleted yet/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "All changes" })).not.toBeInTheDocument();
  });

  it("is in the navigation rail", async () => {
    open();
    const nav = await screen.findByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "History" })).toHaveAttribute("aria-current", "page");
  });
});
