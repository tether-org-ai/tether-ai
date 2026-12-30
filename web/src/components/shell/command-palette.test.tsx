import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
});

const found = (key: string, title: string | null) => ({
  session: {
    key,
    agent: "claude",
    agent_name: "Claude",
    profile_id: "p",
    profile_label: null,
    account_email: null,
    account_name: null,
    title,
    cwd: "/work/tether",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-10T10:00:00Z",
    message_count: 1,
    size_bytes: 1,
    est_tokens: null,
    models: [],
    surfaces: [],
    started_in: "cli",
    archived: false,
    listed_in: [],
    history_profiles: [],
    live: false,
  },
  hits: [],
  title_match: true,
});

function server() {
  const searches: string[] = [];
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "/api/search/filters": () =>
      json({ agents: [{ value: "codex", name: "Codex", count: 5 }], accounts: [], projects: [] }),
    "/api/sessions/s1": () => json({ code: "NOT_FOUND", detail: "gone" }, 404),
    "/api/search": (request) => {
      const params = new URL(request.url).searchParams;
      searches.push(params.get("q") ?? "");
      const q = params.get("q") ?? "";
      return json({
        query: { terms: [{ text: q, phrase: false }], agents: [], accounts: [], projects: [], roles: [], after: null },
        total: 2,
        matches: 2,
        results: [found("s1", "Fix the limiter"), found("s2", null)],
        facets: { agents: [], projects: [] },
        problems: [],
      });
    },
  });
  return searches;
}

const palette = () => screen.findByRole("dialog", { name: "Go to" });
const box = () => screen.findByRole("combobox", { name: "Go to a screen or a session" });

describe("the command palette", () => {
  it("opens with Ctrl K, focuses its box, lists the screens, and closes on Escape giving focus back", async () => {
    server();
    renderApp("/");
    const opener = await screen.findByRole("heading", { name: "Sessions" });
    expect(opener).toBeInTheDocument();
    await userEvent.keyboard("{Control>}k{/Control}");
    const dialog = await palette();
    expect(await box()).toHaveFocus();
    const options = within(dialog).getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      "SessionsScreen",
      "SearchScreen",
      "SkillsScreen",
      "MCP serversScreen",
      "AccountsScreen",
      "HistoryScreen",
      "SettingsScreen",
      "WelcomeScreen",
      "Sign outAction",
    ]);
    expect(options[0]).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Go to" })).not.toBeInTheDocument();
    });
  });

  it("opens with ⌘ K as well, and Ctrl K again closes it", async () => {
    server();
    renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Meta>}k{/Meta}");
    await palette();
    await userEvent.keyboard("{Control>}k{/Control}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Go to" })).not.toBeInTheDocument();
    });
  });

  it("moves with the arrow keys, wrapping round, and goes to the screen on Enter", async () => {
    server();
    const { router } = renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Control>}k{/Control}");
    const input = await box();
    await userEvent.keyboard("{ArrowDown}");
    expect(nth(screen.getAllByRole("option"), 1)).toHaveAttribute("aria-selected", "true");
    expect(input).toHaveAttribute("aria-activedescendant", nth(screen.getAllByRole("option"), 1).id);
    await userEvent.keyboard("{ArrowDown}{ArrowDown}");
    expect(nth(screen.getAllByRole("option"), 3)).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowDown>6/}"); // 3 + 6 is past the last of nine: round to the first
    expect(nth(screen.getAllByRole("option"), 0)).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowUp>8/}{Enter}");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/search");
    });
    expect(screen.queryByRole("dialog", { name: "Go to" })).not.toBeInTheDocument();
  });

  it("lists the screens that match, then the sessions found, then a search of everything", async () => {
    const searches = server();
    renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.type(await box(), "se");
    await waitFor(() => {
      // The last part of a session's detail is how long ago: it depends on the day the test runs, so it is cut off.
      expect(screen.getAllByRole("option").map((o) => o.textContent.replace(/ · [^·]*ago$/, ""))).toEqual([
        "SessionsScreen",
        "SearchScreen",
        "MCP serversScreen",
        "SettingsScreen",
        "Fix the limiterClaude · tether",
        "Untitled sessionClaude · tether",
        "Search all sessions for “se”",
      ]);
    });
    expect(searches).toEqual(["se"]);
  });

  it("asks the server once the typing pauses, not at every key, and not for a single letter", async () => {
    const searches = server();
    renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.type(await box(), "r");
    await new Promise((resolve) => setTimeout(resolve, 350));
    expect(searches).toEqual([]);
    await userEvent.type(await box(), "ate");
    await waitFor(() => {
      expect(searches).toEqual(["rate"]);
    });
  });

  it("opens a session on Enter or on a click", async () => {
    server();
    const { router } = renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.type(await box(), "limiter");
    const session = await screen.findByRole("option", { name: /Fix the limiter/ });
    await userEvent.click(session);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/sessions/s1");
    });
  });

  it("searches everything for the text when that line is chosen", async () => {
    server();
    const { router } = renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.type(await box(), "rate limit");
    await userEvent.click(await screen.findByRole("option", { name: "Search all sessions for “rate limit”" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/search");
    });
    expect(router.state.location.search).toMatchObject({ q: "rate limit" });
  });

  it("starts empty each time it is opened", async () => {
    server();
    renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.type(await box(), "abc");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Go to" })).not.toBeInTheDocument();
    });
    await userEvent.keyboard("{Control>}k{/Control}");
    expect(await box()).toHaveValue("");
  });

  it("opens while a text box has focus, without typing a k into it", async () => {
    server();
    renderApp("/search");
    const field = await screen.findByRole("combobox", { name: "Search sessions" });
    await userEvent.click(field);
    await userEvent.keyboard("{Control>}k{/Control}");
    await palette();
    expect(field).toHaveValue("");
  });
});

describe("the filters in the palette", () => {
  it("offers a filter's values, fills the box with the one chosen, and keeps going from there", async () => {
    const searches = server();
    const { router } = renderApp("/");
    await screen.findByRole("heading", { name: "Sessions" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.type(await box(), "limit agent:co");
    const option = await screen.findByRole("option", { name: /^codex/ });
    expect(option).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Enter}");
    expect(await box()).toHaveValue("limit agent:codex ");
    expect(await box()).toHaveFocus();
    await waitFor(() => {
      expect(searches).toContain("limit agent:codex");
    });
    await userEvent.click(screen.getByRole("option", { name: "Search all sessions for “limit agent:codex”" }));
    await waitFor(() => {
      expect(router.state.location.search).toMatchObject({ q: "limit agent:codex" });
    });
  });
});

describe("the search bar of the top bar", () => {
  const bar = () => screen.findByRole("button", { name: /Search every message, title and project/ });

  it("opens the same popup as Ctrl K when it is clicked, ready to type in", async () => {
    server();
    const { router } = renderApp("/");
    await userEvent.click(await bar());
    expect(await palette()).toBeInTheDocument();
    expect(await box()).toHaveFocus();
    await userEvent.keyboard("retry budget");
    await userEvent.click(await screen.findByRole("option", { name: "Search all sessions for “retry budget”" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/search");
    });
    expect(router.state.location.search).toMatchObject({ q: "retry budget" });
  });

  it("opens it from the keyboard too, and has focus again when the popup is closed", async () => {
    server();
    renderApp("/");
    (await bar()).focus();
    await userEvent.keyboard("{Enter}");
    expect(await palette()).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Go to" })).not.toBeInTheDocument();
    });
    expect(await bar()).toHaveFocus();
  });

  it("is one button in a labelled search landmark, with no second box to type in", async () => {
    server();
    renderApp("/");
    const landmark = await screen.findByRole("search", { name: "Quick search" });
    expect(within(landmark).getAllByRole("button")).toHaveLength(1);
    expect(within(landmark).queryByRole("combobox")).not.toBeInTheDocument();
  });
});
