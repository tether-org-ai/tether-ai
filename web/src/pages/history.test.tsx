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
  it("has the title and the sentence about when a change can be undone", async () => {
    open();
    expect(await screen.findByRole("heading", { level: 1, name: "History" })).toBeInTheDocument();
    expect(
      screen.getByText("Every change tether.ai made. A change can be undone only when it is made, for 5 seconds."),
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
    ).toEqual(["When", "Change", "Where", "Result"]);
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("Nothing has been changed yet. Changes Tether.ai makes will show here.");
  });

  it("lists the changes with how they ended, and offers no way to undo them", async () => {
    open([CHANGE, { ...CHANGE, id: "02", title: "Delete a session", status: "undone", undoable: false }]);
    const table = await screen.findByRole("table", { name: "All changes" });
    await within(table).findByText("Rename a session");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent("Rename a session");
    expect(rows[1]).toHaveTextContent("/home/me/.claude/projects/p/s.jsonl and 1 more");
    expect(rows[1]).toHaveTextContent("Done");
    expect(rows[2]).toHaveTextContent("Undone");
    expect(within(table).queryByRole("button")).not.toBeInTheDocument();
  });

  it("lists the sessions that stayed deleted on the other tab, with no Restore", async () => {
    open([
      { ...CHANGE, id: "d1", kind: "delete", title: "Delete “Fix the login bug”" },
      { ...CHANGE, id: "d2", kind: "delete", title: "Delete “Back again”", status: "undone", undoable: false },
      { ...CHANGE, id: "r1", kind: "rename", title: "Rename a session" },
    ]);
    await userEvent.click(await screen.findByRole("tab", { name: "Deleted items" }));
    const table = await screen.findByRole("table", { name: "Deleted items" });
    const rows = await within(table).findAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("Delete “Fix the login bug”");
    expect(within(table).queryByRole("button")).not.toBeInTheDocument();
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
