import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the history screen", () => {
  it("says that nothing has been changed in this version, and is in the navigation rail", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
    });
    renderApp("/history");
    expect(await screen.findByRole("heading", { name: "History" })).toBeInTheDocument();
    const empty = within(screen.getByRole("region", { name: "Operations" }));
    expect(empty.getByRole("heading", { name: "Nothing has been changed" })).toBeInTheDocument();
    expect(empty.getByText(/only reads your agents/)).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "History" })).toHaveAttribute("aria-current", "page");
  });
});
