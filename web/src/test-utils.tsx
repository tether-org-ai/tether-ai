import { RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";

import { Providers } from "./providers";
import { createApp, memoryHistory } from "./router";

type Handler = (request: Request) => Response | Promise<Response>;

/**
 * Answer every `fetch` of a test from a table. A key is `"GET /api/x"` or just `"/api/x"` (any method). A request with
 * no entry is a test mistake: it fails loudly. The mock records each request as `fetchMock.mock.calls`.
 */
export function stubApi(routes: Record<string, Handler>): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(new URL(String(input), "http://localhost"), init);
    const path = new URL(request.url).pathname;
    const handler = routes[`${request.method} ${path}`] ?? routes[path];
    if (!handler) return Promise.reject(new Error(`no stub for ${request.method} ${path}`));
    return Promise.resolve(handler(request));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

export const STATUS = {
  version: "1.0.0",
  read_only: false,
  adapters: [],
  warnings: [],
  index: { sessions: 6, profiles: 3, last_full_scan: null, scan: null, watcher: "running" },
};

export function authStatus(setupRequired: boolean, username: string | null): Response {
  return json({ setup_required: setupRequired, authenticated: username !== null, username });
}

/** The whole app at an address, with a fresh query cache. */
export function renderApp(path = "/") {
  const { queryClient, router } = createApp({ history: memoryHistory(path), retries: 0 });
  const view = render(
    <Providers queryClient={queryClient}>
      <RouterProvider router={router} />
    </Providers>,
  );
  return { ...view, router, queryClient };
}

/** One component inside the providers, for tests of a single piece. */
export function renderWithProviders(ui: ReactElement) {
  const { queryClient } = createApp({ retries: 0 });
  return { ...render(<Providers queryClient={queryClient}>{ui}</Providers>), queryClient };
}
