import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, nth, renderApp, STATUS, stubApi } from "../test-utils";

const DETAIL = {
  key: "abc123",
  agent: "claude",
  agent_name: "Claude",
  profile_id: "claude:~/.claude",
  profile_label: null,
  account_email: "me@example.com",
  account_name: null,
  title: "Fix the login bug",
  cwd: "/work/tether",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
  message_count: 3,
  size_bytes: 4096,
  est_tokens: 1500,
  models: ["claude-opus-5-5"],
  surfaces: ["cli"],
  started_in: "cli",
  archived: false,
  listed_in: [],
  live: false,
  resume_command: "claude --resume abc123",
  sources: [],
};

function msg(index: number, extra: Record<string, unknown> = {}) {
  return {
    id: `m${String(index)}`,
    parent_id: index === 0 ? null : `m${String(index - 1)}`,
    role: index % 2 === 0 ? "user" : "assistant",
    timestamp: "2026-12-10T10:00:00Z",
    model: index % 2 === 0 ? null : "claude-opus-5-5",
    surface: null,
    blocks: [{ type: "text", text: `Message number ${String(index)}` }],
    usage: null,
    other_branches: 0,
    ...extra,
  };
}

const page = (offset: number, count: number, total: number) =>
  json({
    items: Array.from({ length: count }, (_, i) => msg(offset + i)),
    total,
    offset,
    next_offset: offset + count < total ? offset + count : null,
    prev_offset: offset > 0 ? Math.max(0, offset - 200) : null,
    focus: null,
  });

interface Server {
  messageCalls: URLSearchParams[];
}

function server(routes: Record<string, (request: Request) => Response | Promise<Response>> = {}): Server {
  const state: Server = { messageCalls: [] };
  stubApi({
    "/api/auth/status": () => authStatus(false, "yasser"),
    "/api/system/status": () => json(STATUS),
    ...EMPTY_SESSIONS,
    "/api/sessions/abc123": () => json(DETAIL),
    "/api/sessions/abc123/messages": (request) => {
      state.messageCalls.push(new URL(request.url).searchParams);
      return page(0, 3, 3);
    },
    ...routes,
  });
  return state;
}

beforeEach(() => {
  // jsdom lays nothing out: every message would measure 0 high and all of them would count as in view.
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(150);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the session viewer", () => {
  it("shows the session's facts and its messages", async () => {
    server();
    const { router } = renderApp("/sessions/abc123");
    expect(await screen.findByRole("heading", { name: "Fix the login bug" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/sessions/abc123");
    const facts = screen.getByText("Agent").closest("dl");
    expect(facts).not.toBeNull();
    for (const text of ["Claude", "me@example.com", "tether", "3", "4.0 KB", "about 1,500", "cli"]) {
      expect(within(facts as HTMLElement).getAllByText(text).length).toBeGreaterThan(0);
    }
    expect(await screen.findByText("Message number 0")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(3);
    const back = within(screen.getByRole("main")).getByRole("link", { name: "Sessions" });
    expect(back).toHaveAttribute("href", "/");
  });

  it("shows the resume command and copies it", async () => {
    server();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    renderApp("/sessions/abc123");
    expect(await screen.findByText("claude --resume abc123")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Copy the resume command" }));
    expect(writeText).toHaveBeenCalledWith("claude --resume abc123");
    expect(await screen.findByRole("button", { name: "Copy the resume command: copied" })).toBeInTheDocument();
  });

  it("says so when the browser refuses to copy", async () => {
    server();
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockRejectedValue(new Error("no")) },
      configurable: true,
    });
    renderApp("/sessions/abc123");
    await userEvent.click(await screen.findByRole("button", { name: "Copy the resume command" }));
    expect(await screen.findByText(/Could not copy/)).toBeInTheDocument();
  });

  it("has no resume line when the agent cannot say how to resume", async () => {
    server({ "/api/sessions/abc123": () => json({ ...DETAIL, resume_command: null, archived: true, live: true }) });
    renderApp("/sessions/abc123");
    await screen.findByRole("heading", { name: "Fix the login bug" });
    expect(screen.queryByText("Resume")).not.toBeInTheDocument();
    expect(screen.getByText("Archived")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
  });

  it("renders a window of a long session, and loads the page of the messages scrolled to", async () => {
    const state = server({
      "/api/sessions/abc123": () => json({ ...DETAIL, message_count: 1000 }),
      "/api/sessions/abc123/messages": (request) => {
        const url = new URL(request.url);
        state.messageCalls.push(url.searchParams);
        return page(Number(url.searchParams.get("offset")), 200, 1000);
      },
    });
    renderApp("/sessions/abc123");
    await screen.findByText("Message number 0");
    expect(screen.getAllByRole("article").length).toBeLessThan(20);
    expect(state.messageCalls.map((p) => p.get("offset"))).toEqual(["0"]);
    const feed = screen.getByRole("feed", { name: "Messages" });
    act(() => {
      feed.scrollTop = 150 * 250 + 12 * 250;
      fireEvent.scroll(feed);
    });
    expect((await screen.findAllByText(/Message number 2\d\d$/)).length).toBeGreaterThan(0);
    expect(state.messageCalls.map((p) => p.get("offset"))).toContain("200");
  });

  it("shows a failed page with a way to try again", async () => {
    let fail = true;
    server({
      "/api/sessions/abc123/messages": () =>
        fail ? json({ code: "SESSION_UNREADABLE", detail: "The transcript could not be read." }, 500) : page(0, 3, 3),
    });
    renderApp("/sessions/abc123");
    expect(await screen.findByText("The transcript could not be read.")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Message number 0")).toBeInTheDocument();
  });

  it("says when a session has no messages", async () => {
    server({ "/api/sessions/abc123/messages": () => page(0, 0, 0) });
    renderApp("/sessions/abc123");
    expect(await screen.findByText("This session has no messages.")).toBeInTheDocument();
  });

  it("says when the session is not found, and links back to the list", async () => {
    server({
      "/api/sessions/abc123": () => json({ code: "NOT_FOUND", detail: "There is no session with this key." }, 404),
    });
    renderApp("/sessions/abc123");
    expect(await screen.findByRole("heading", { name: "Session not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to sessions" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("says what went wrong when the session cannot be opened, and tries again", async () => {
    let fail = true;
    server({
      "/api/sessions/abc123": () =>
        fail ? json({ code: "INTERNAL_ERROR", detail: "The index is busy." }, 500) : json(DETAIL),
    });
    renderApp("/sessions/abc123");
    expect(await screen.findByRole("heading", { name: "The session could not be opened" })).toBeInTheDocument();
    expect(screen.getByText("The index is busy.")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Fix the login bug" })).toBeInTheDocument();
  });

  it("opens a session from the list", async () => {
    server({
      "/api/sessions": () =>
        json({
          items: [{ ...DETAIL, sources: undefined, resume_command: undefined }],
          total: 1,
          next_cursor: null,
        }),
    });
    renderApp("/");
    await userEvent.click(await screen.findByRole("link", { name: "Fix the login bug" }));
    expect(await screen.findByText("Message number 1")).toBeInTheDocument();
    await waitFor(() => {
      expect(nth(screen.getAllByRole("heading", { level: 1 }), 0)).toHaveTextContent("Fix the login bug");
    });
  });
});
