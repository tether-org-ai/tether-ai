import { useEffect, useState } from "react";

import { fetchHealth, type Health } from "./api/health";
import mark from "./tether-mark.svg";

type ApiState = { kind: "loading" } | { kind: "ok"; health: Health } | { kind: "down"; reason: string };

export function App() {
  const [api, setApi] = useState<ApiState>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((health) => {
        setApi({ kind: "ok", health });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setApi({ kind: "down", reason: String(error) });
      });
    return () => {
      controller.abort();
    };
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: 48 }}>
      <h1 style={{ display: "flex", alignItems: "center", gap: 12, margin: 0 }}>
        <img src={mark} alt="" width={40} height={40} />
        Tether.ai
      </h1>
      <p>The web app is being built. See the implementation map in docs/.</p>
      <p role="status">
        {api.kind === "loading" && "Connecting to the API…"}
        {api.kind === "ok" && `API ok · version ${api.health.version}`}
        {api.kind === "down" && `API unreachable (${api.reason})`}
      </p>
    </main>
  );
}
