import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { authStatus, EMPTY_SESSIONS, json, renderApp, STATUS, stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const problem = (status: number, code: string, detail: string, extra: object = {}, headers = {}) =>
  json({ type: "about:blank", title: code, status, detail, code, request_id: "r1", ...extra }, status, {
    ...headers,
    "content-type": "application/problem+json",
  });

function path(router: { state: { location: { pathname: string } } }): string {
  return router.state.location.pathname;
}

describe("where the app starts", () => {
  it("sends a visitor with no admin to /setup", async () => {
    stubApi({ "/api/auth/status": () => authStatus(true, null) });
    const { router } = renderApp("/");
    await screen.findByRole("heading", { name: "Create the admin account" });
    expect(path(router)).toBe("/setup");
  });

  it("sends a signed-out visitor to /login", async () => {
    stubApi({ "/api/auth/status": () => authStatus(false, null) });
    const { router } = renderApp("/");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(path(router)).toBe("/login");
  });

  it("keeps /login and /setup closed to the wrong visitor", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, "yasser"),
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
    });
    const first = renderApp("/login");
    await screen.findByRole("heading", { name: "Sessions" });
    expect(path(first.router)).toBe("/");
    first.unmount();
    const second = renderApp("/setup");
    await screen.findByRole("heading", { name: "Sessions" });
    expect(path(second.router)).toBe("/");
  });

  it("sends a signed-out visitor away from /setup once an admin exists", async () => {
    stubApi({ "/api/auth/status": () => authStatus(false, null) });
    const { router } = renderApp("/setup");
    await screen.findByRole("heading", { name: "Sign in" });
    expect(path(router)).toBe("/login");
  });

  it("sends a visitor who is signed out and goes to /login while setup is needed back to /setup", async () => {
    stubApi({ "/api/auth/status": () => authStatus(true, null) });
    const { router } = renderApp("/login");
    await screen.findByRole("heading", { name: "Create the admin account" });
    expect(path(router)).toBe("/setup");
  });
});

describe("the setup screen", () => {
  beforeEach(() => {
    stubApi({ "/api/auth/status": () => authStatus(true, null) });
  });

  it("asks only for a username and a password", async () => {
    renderApp("/setup");
    await screen.findByLabelText("Username");
    expect([...document.querySelectorAll("form input")].map((input) => input.getAttribute("autocomplete"))).toEqual([
      "username",
      "new-password",
      "new-password",
    ]);
    expect(screen.queryByText(/code|terminal/i)).not.toBeInTheDocument();
  });

  it("shows how strong the password is, in words", async () => {
    renderApp("/setup");
    const password = await screen.findByLabelText("Password");
    const meter = screen.getByRole("meter", { name: "Password strength" });
    expect(meter).toHaveAttribute("aria-valuetext", "Empty");
    await userEvent.type(password, "short");
    expect(meter).toHaveAttribute("aria-valuetext", "Too short");
    await userEvent.type(password, " but now a long passphrase");
    expect(meter).toHaveAttribute("aria-valuetext", "Strong");
  });

  it("refuses two passwords that differ, without asking the server", async () => {
    const fetchMock = stubApi({ "/api/auth/status": () => authStatus(true, null) });
    renderApp("/setup");
    await userEvent.type(await screen.findByLabelText("Username"), "yasser");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery staple");
    await userEvent.type(screen.getByLabelText("Password again"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("The two passwords are not the same.")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([request]) => (request as Request).method === "POST")).toBe(false);
  });

  it("creates the admin, signs in and opens the welcome screen", async () => {
    let created = false;
    const bodies: unknown[] = [];
    stubApi({
      "/api/auth/status": () => (created ? authStatus(false, "yasser") : authStatus(true, null)),
      "POST /api/auth/setup": async (request) => {
        bodies.push(await request.json());
        created = true;
        return json({ username: "yasser" });
      },
      "/api/system/status": () => json(STATUS),
      "/api/accounts": () => json({ accounts: [] }),
      ...EMPTY_SESSIONS,
    });
    const { router } = renderApp("/setup");
    await userEvent.type(await screen.findByLabelText("Username"), " yasser ");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery staple");
    await userEvent.type(screen.getByLabelText("Password again"), "correct horse battery staple");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await screen.findByRole("heading", { level: 1, name: /^Found \d+ agents? and/ });
    expect(path(router)).toBe("/welcome");
    expect(bodies).toEqual([{ username: "yasser", password: "correct horse battery staple" }]);
  });

  it("puts the server's password rule on the password field", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(true, null),
      "POST /api/auth/setup": () =>
        problem(422, "INVALID_REQUEST", "This password is too common.", {
          errors: [{ loc: ["body", "password"], message: "This password is too common. Use a few unrelated words." }],
        }),
    });
    renderApp("/setup");
    await userEvent.type(await screen.findByLabelText("Username"), "yasser");
    await userEvent.type(screen.getByLabelText("Password"), "password1234");
    await userEvent.type(screen.getByLabelText("Password again"), "password1234");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText(/too common/)).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true");
  });

  it("says so when the admin already exists", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(true, null),
      "POST /api/auth/setup": () => problem(409, "ALREADY_SET_UP", "The admin account already exists."),
    });
    renderApp("/setup");
    await userEvent.type(await screen.findByLabelText("Username"), "yasser");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery staple");
    await userEvent.type(screen.getByLabelText("Password again"), "correct horse battery staple");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("heading", { name: "Already set up" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  });

  it("explains a server that cannot be reached", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(true, null),
      "POST /api/auth/setup": () => {
        throw new TypeError("Failed to fetch");
      },
    });
    renderApp("/setup");
    await userEvent.type(await screen.findByLabelText("Username"), "yasser");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery staple");
    await userEvent.type(screen.getByLabelText("Password again"), "correct horse battery staple");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not be reached/);
  });
});

describe("the sign-in screen", () => {
  it("signs in and opens the app", async () => {
    let signedIn = false;
    const bodies: unknown[] = [];
    stubApi({
      "/api/auth/status": () => (signedIn ? authStatus(false, "yasser") : authStatus(false, null)),
      "POST /api/auth/login": async (request) => {
        bodies.push(await request.json());
        signedIn = true;
        return json({ username: "yasser" });
      },
      "/api/system/status": () => json(STATUS),
      ...EMPTY_SESSIONS,
    });
    const { router } = renderApp("/login");
    await userEvent.type(await screen.findByLabelText("Username"), "yasser");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery staple");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByRole("heading", { name: "Sessions" });
    expect(path(router)).toBe("/");
    expect(bodies).toEqual([{ username: "yasser", password: "correct horse battery staple" }]);
  });

  it("says wrong username or password, and clears the password", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, null),
      "POST /api/auth/login": () => problem(401, "INVALID_CREDENTIALS", "Wrong username or password."),
    });
    renderApp("/login");
    await userEvent.type(await screen.findByLabelText("Username"), "yasser");
    await userEvent.type(screen.getByLabelText("Password"), "nope nope nope nope");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Wrong username or password.")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(screen.getByLabelText("Username")).toHaveValue("yasser");
  });

  it("shows the wait after too many failures, counts it down and then allows another try", async () => {
    stubApi({
      "/api/auth/status": () => authStatus(false, null),
      "POST /api/auth/login": () =>
        problem(
          429,
          "TOO_MANY_ATTEMPTS",
          "Too many failed sign-in attempts. Try again in 3 seconds.",
          {},
          { "retry-after": "3" },
        ),
    });
    renderApp("/login");
    await userEvent.type(await screen.findByLabelText("Username"), "yasser");
    await userEvent.type(screen.getByLabelText("Password"), "whatever it is today");
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Too many failed attempts. Try again in 3 seconds.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeDisabled();
    await vi.advanceTimersByTimeAsync(2_000);
    expect(screen.getByText("Too many failed attempts. Try again in 1 second.")).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(1_500);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
    });
    expect(screen.queryByText(/Too many failed attempts/)).not.toBeInTheDocument();
  });
});
