import { useQuery } from "@tanstack/react-query";

import { fetchHealth } from "../api/health";
import { Badge } from "../components/ui/badge";
import { Spinner } from "../components/ui/spinner";
import { describeError } from "../lib/problem";
import mark from "../tether-mark.svg";

/** Placeholder until the shell arrives (7.1.2): shows that the app reaches the API through the typed client. */
export function Home() {
  const health = useQuery({ queryKey: ["health"], queryFn: ({ signal }) => fetchHealth(signal) });
  return (
    <main className="mx-auto max-w-2xl p-12">
      <h1 className="flex items-center gap-3 text-2xl font-semibold">
        <img src={mark} alt="" width={40} height={40} />
        Tether.ai
      </h1>
      <p className="mt-4 text-muted">The web app is being built. See the implementation map in docs/.</p>
      <p role="status" className="mt-4">
        {health.isPending && <Spinner label="Connecting to the API" />}
        {health.isSuccess && <Badge tone="ok">{`API ok · version ${health.data.version}`}</Badge>}
        {health.isError && <Badge tone="danger">{`API unreachable (${describeError(health.error)})`}</Badge>}
      </p>
    </main>
  );
}
