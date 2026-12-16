import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

function open() {
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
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

  it("has the table's columns and, as nothing has been changed in this version, one empty row", async () => {
    open();
    const table = await screen.findByRole("table", { name: "All changes" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((header) => header.textContent),
    ).toEqual(["When", "Change", "Where", "Result", "Actions"]);
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("Nothing has been changed yet. Changes you make in release 2 will show here.");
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
