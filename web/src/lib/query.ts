import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "./problem";

/**
 * Server data lives in TanStack Query (SDD 13.5). A 4xx answer is a decision of the server, so it is not retried; a
 * network failure or 5xx is, twice. Data is fresh for 5 seconds: the event stream invalidates it sooner when it changes.
 */
export function makeQueryClient({ retries = 2 }: { retries?: number } = {}): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        refetchOnWindowFocus: false,
        retry: (failures, error) => failures < retries && !(error instanceof ApiError && error.status < 500),
      },
    },
  });
}
