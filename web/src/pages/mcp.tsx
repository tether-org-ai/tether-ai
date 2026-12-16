import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { MatrixTable } from "../components/extensions/matrix-table";
import { PlaceNav } from "../components/extensions/place-nav";
import { SecretValue, type SecretState } from "../components/extensions/secret-value";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { Tabs } from "../components/ui/tabs";
import { useToast } from "../components/ui/use-toast";
import { agentName } from "../lib/agents";
import {
  mcpMatrixQuery,
  mcpServerQuery,
  placesOf,
  revealSecret,
  serverJson,
  type McpDetail,
  type RevealField,
} from "../lib/extensions";
import { describeError } from "../lib/problem";

/** `/mcp`: every MCP server by the config file it lives in (SDD 13.2). */
export function McpPage() {
  const matrix = useQuery(mcpMatrixQuery);
  return (
    <div className="flex h-full flex-col gap-4">
      <h1 className="text-xl font-semibold">MCP servers</h1>
      {matrix.isPending && <Spinner label="Reading the MCP servers" />}
      {matrix.isError && (
        <div role="alert" className="flex flex-col items-start gap-2 text-danger">
          <p>{describeError(matrix.error)}</p>
          <Button
            onClick={() => {
              void matrix.refetch();
            }}
          >
            Try again
          </Button>
        </div>
      )}
      {matrix.isSuccess &&
        (matrix.data.rows.length === 0 ? (
          <p className="text-muted">No MCP servers were found in the config files of your agents.</p>
        ) : (
          <MatrixTable
            matrix={matrix.data}
            noun="MCP servers"
            linkTo={(name, place) => ({ to: "/mcp/$name", name, place })}
            cellNote={(cell) => {
              const { transport, enabled } = cell.detail ?? {};
              const kind = typeof transport === "string" ? transport : "";
              return enabled === false ? `${kind} · disabled` : kind;
            }}
          />
        ))}
    </div>
  );
}

/** How long a value stays in clear on the page before it hides itself. */
export const REVEAL_SECONDS = 30;

/**
 * Which secret is in clear, and when to hide it again. One at a time: showing another hides the first. It hides after
 * `REVEAL_SECONDS`, when the page is left or put in the background, and on request. The value lives in this state
 * only, never in the query cache.
 */
function useReveal(serverKey: string) {
  const toast = useToast();
  const [state, setState] = useState<SecretState>({ shownId: null, value: null, busyId: null });
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const current = useRef<string | null>(null);

  const hide = useCallback(() => {
    clearTimeout(timer.current);
    current.current = null;
    setState({ shownId: null, value: null, busyId: null });
  }, []);

  useEffect(() => {
    function onVisibility() {
      if (document.hidden) hide();
    }
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      clearTimeout(timer.current);
    };
  }, [hide]);

  const reveal = useCallback(
    async (id: string, field: RevealField, name: string) => {
      clearTimeout(timer.current);
      current.current = id;
      setState({ shownId: null, value: null, busyId: id });
      try {
        const value = await revealSecret(serverKey, field, name);
        if (current.current !== id) return; // another was asked for, or it was hidden, while this was on its way
        setState({ shownId: id, value, busyId: null });
        timer.current = setTimeout(hide, REVEAL_SECONDS * 1_000);
      } catch (error) {
        if (current.current !== id) return;
        current.current = null;
        setState({ shownId: null, value: null, busyId: null });
        toast.show(describeError(error), "error");
      }
    },
    [serverKey, hide, toast],
  );

  return { state, reveal, hide };
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-1 border-b border-border py-2 md:grid-cols-[12rem_1fr] md:gap-4">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="min-w-0 text-sm">{children}</dd>
    </div>
  );
}

function McpForm({ server, secrets }: { server: McpDetail; secrets: ReturnType<typeof useReveal> }) {
  const { state, reveal, hide } = secrets;
  const onReveal = (field: RevealField, name: string) => (id: string) => {
    void reveal(id, field, name);
  };
  const named = (field: "env" | "headers", values: Record<string, string>) =>
    Object.keys(values)
      .sort()
      .map((name) => (
        <Row key={`${field}:${name}`} label={name}>
          <SecretValue
            id={`${field}:${name}`}
            label={name}
            masked={values[name] ?? ""}
            state={state}
            onReveal={onReveal(field, name)}
            onHide={hide}
          />
        </Row>
      ));
  return (
    <dl>
      <Row label="Transport">{server.transport}</Row>
      <Row label="Status">
        <Badge tone={server.enabled ? "ok" : "neutral"}>{server.enabled ? "Enabled" : "Disabled"}</Badge>
      </Row>
      {server.command !== null && (
        <Row label="Command">
          <code className="font-mono">{server.command}</code>
        </Row>
      )}
      {server.args.map((arg, index) => (
        <Row key={index} label={index === 0 ? "Arguments" : ""}>
          <SecretValue
            id={`args:${String(index)}`}
            label={`argument ${String(index + 1)}`}
            masked={arg}
            state={state}
            onReveal={onReveal("args", String(index))}
            onHide={hide}
          />
        </Row>
      ))}
      {server.url !== null && (
        <Row label="URL">
          <SecretValue
            id="url:"
            label="the URL"
            masked={server.url}
            state={state}
            onReveal={onReveal("url", "")}
            onHide={hide}
          />
        </Row>
      )}
      {named("env", server.env)}
      {named("headers", server.headers)}
      {server.extra_keys.length > 0 && (
        <Row label="Other settings">
          <span className="text-muted">Kept as they are: {server.extra_keys.join(", ")}</span>
        </Row>
      )}
    </dl>
  );
}

function McpBody({ serverKey }: { serverKey: string }) {
  const server = useQuery(mcpServerQuery(serverKey));
  const secrets = useReveal(serverKey);
  if (server.isPending) return <Spinner label="Opening the server" />;
  if (server.isError) {
    return (
      <p role="alert" className="text-danger">
        {describeError(server.error)}
      </p>
    );
  }
  const s = server.data;
  return (
    <div className="flex flex-col gap-4">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-4">
        <div>
          <dt className="text-xs text-muted">Agent</dt>
          <dd>{agentName(s.agent) === s.agent ? s.agent_name : agentName(s.agent)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Scope</dt>
          <dd>{s.project === null ? s.scope : `${s.scope} · ${s.project}`}</dd>
        </div>
        <div className="col-span-2">
          <dt className="text-xs text-muted">Config file</dt>
          <dd className="truncate font-mono text-xs" title={s.source}>
            {s.source}
          </dd>
        </div>
      </dl>
      <p className="text-sm text-muted">
        Read-only. Secrets are masked; <em>Show</em> reads one from the config file and hides it again after{" "}
        {REVEAL_SECONDS} seconds.
      </p>
      <Tabs
        label="How to view the server"
        onValueChange={secrets.hide}
        items={[
          { value: "form", label: "Form", content: <McpForm server={s} secrets={secrets} /> },
          {
            value: "json",
            label: "JSON",
            content: (
              <pre
                aria-label="The server as JSON, with secrets masked"
                className="overflow-auto rounded-lg border border-border bg-surface-2 p-3 font-mono text-xs"
              >
                {serverJson(s)}
              </pre>
            ),
          },
        ]}
      />
    </div>
  );
}

/** `/mcp/$name`: one server in the place chosen, as a form or as JSON, read-only (SDD 13.2). */
export function McpDetailPage({ name, place }: { name: string; place: string | undefined }) {
  const matrix = useQuery(mcpMatrixQuery);
  const navigate = useNavigate();
  const places = matrix.data === undefined ? [] : placesOf(matrix.data, name);
  const chosen = places.find(({ column }) => column.id === place) ?? places[0];
  const chosenId = chosen?.column.id;

  // An address with no place, or one that is not a place of this server, is made into the one that is shown.
  useEffect(() => {
    if (chosenId !== undefined && chosenId !== place) {
      void navigate({ to: "/mcp/$name", params: { name }, search: { place: chosenId }, replace: true });
    }
  }, [chosenId, place, name, navigate]);

  if (matrix.isPending) return <Spinner label="Opening the server" />;
  if (matrix.isError) {
    return (
      <p role="alert" className="text-danger">
        {describeError(matrix.error)}
      </p>
    );
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4">
      <p className="text-sm">
        <Link to="/mcp" className="text-muted hover:underline">
          MCP servers
        </Link>
      </p>
      <h1 className="text-xl font-semibold">{name}</h1>
      {chosen === undefined ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p>There is no MCP server with this name. It may have been removed.</p>
          <Link to="/mcp" className="rounded-md border border-border px-3 py-1.5 text-sm">
            Back to MCP servers
          </Link>
        </div>
      ) : (
        <>
          <PlaceNav kind="mcp" name={name} places={places} label="Places with this server" />
          {chosen.cell.key !== null && chosen.cell.key !== undefined && (
            // Keyed by the server, so a secret shown for one place is gone when another is chosen.
            <McpBody key={chosen.cell.key} serverKey={chosen.cell.key} />
          )}
        </>
      )}
    </div>
  );
}
