import { QueryCache, QueryClient } from "@tanstack/react-query";

import { ApiError } from "./problem";

export interface QueryClientOptions {
  /** How many times a failed query is tried again (a 4xx answer never is). Tests pass 0. */
  retries?: number;
  /** Called when any query is refused because the sign-in ended (idle, signed out elsewhere, password reset). */
  onSignedOut?: () => void;
}

/**
 * Server data lives in TanStack Query (SDD 13.5). A 4xx answer is a decision of the server, so it is not retried; a
 * network failure or 5xx is, twice. Data is fresh for 5 seconds: the event stream invalidates it sooner when it changes.
 */
export function makeQueryClient({ retries = 2, onSignedOut }: QueryClientOptions = {}): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        if (error instanceof ApiError && error.status === 401 && error.code === "UNAUTHENTICATED") onSignedOut?.();
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        refetchOnWindowFocus: false,
        retry: (failures, error) => failures < retries && !(error instanceof ApiError && error.status < 500),
      },
    },
  });
}
