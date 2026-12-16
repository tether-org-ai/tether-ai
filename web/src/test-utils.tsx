import { RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";

import { makeQueryClient } from "./lib/query";
import { Providers } from "./providers";
import { createAppRouter, memoryHistory } from "./router";

/** Answer every `fetch` of a test from a table of path → what to send. An unlisted path is a test mistake: it fails. */
export function stubApi(routes: Record<string, () => Response | Promise<Response>>): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = new URL(input instanceof Request ? input.url : String(input), "http://localhost");
    const handler = routes[url.pathname];
    if (!handler) return Promise.reject(new Error(`no stub for ${url.pathname}`));
    return Promise.resolve(handler());
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

/** The whole app at an address, with a fresh query cache. */
export function renderApp(path = "/") {
  const queryClient = makeQueryClient({ retries: 0 });
  const router = createAppRouter(queryClient, memoryHistory(path));
  const view = render(
    <Providers queryClient={queryClient}>
      <RouterProvider router={router} />
    </Providers>,
  );
  return { ...view, router, queryClient };
}

/** One component inside the providers, for tests of a single piece. */
export function renderWithProviders(ui: ReactElement) {
  const queryClient = makeQueryClient({ retries: 0 });
  return { ...render(<Providers queryClient={queryClient}>{ui}</Providers>), queryClient };
}
