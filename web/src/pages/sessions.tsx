import { useQuery } from "@tanstack/react-query";

import { Spinner } from "../components/ui/spinner";
import { systemStatusQuery } from "../lib/auth";

/** The sessions screen. The list and its filters arrive in phase 7.2; until then it says what the index holds. */
export function Sessions() {
  const status = useQuery(systemStatusQuery);
  return (
    <>
      <h1 className="text-xl font-semibold">Sessions</h1>
      <p role="status" className="mt-3 text-muted">
        {status.isPending && <Spinner label="Reading the index" />}
        {status.isSuccess &&
          `${String(status.data.index.sessions)} sessions from ${String(status.data.index.profiles)} profiles are indexed.`}
      </p>
    </>
  );
}
