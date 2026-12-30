import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { Aside } from "../components/extensions/aside";
import { MatrixTable } from "../components/extensions/matrix-table";
import { PluginNote, ReadOnlyButton } from "../components/extensions/read-only";
import { MCP_WORDS } from "../components/extensions/state-cell";
import { SyncGroups } from "../components/extensions/sync-groups";
import { SecretValue, type SecretState } from "../components/extensions/secret-value";
import { Page } from "../components/shell/page";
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
  type Matrix,
  type McpDetail,
  type RevealField,
  type Row as MatrixRow,
} from "../lib/extensions";
import { describeError } from "../lib/problem";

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
    <div className="grid gap-1 border-b border-rule py-2 text-[13px] md:grid-cols-[7rem_1fr] md:gap-3">
      <dt className="text-quiet">{label}</dt>
      <dd className="min-w-0">{children}</dd>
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
        <div key={`${field}:${name}`} className="mt-3">
          <SecretValue
            id={`${field}:${name}`}
            label={name}
            name={name}
            masked={values[name] ?? ""}
            state={state}
            onReveal={onReveal(field, name)}
            onHide={hide}
          />
        </div>
      ));
  return (
    <>
      <dl>
        <Row label="Transport">{server.transport}</Row>
        <Row label="Status">
          <Badge tone={server.enabled ? "success" : "neutral"}>{server.enabled ? "Enabled" : "Disabled"}</Badge>
        </Row>
        {server.command !== null && (
          <Row label="Command">
            <code className="font-mono text-code">{server.command}</code>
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
        {server.extra_keys.length > 0 && (
          <Row label="Other settings">
            <span className="text-quiet">Kept as they are: {server.extra_keys.join(", ")}</span>
          </Row>
        )}
      </dl>
      {named("env", server.env)}
      {named("headers", server.headers)}
    </>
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
    <>
      <div className="text-[13px] leading-5 text-quiet">
        <p>
          {agentName(s.agent) === s.agent ? s.agent_name : agentName(s.agent)} ·{" "}
          {s.project === null ? s.scope : `${s.scope} · ${s.project}`}
        </p>
        <p className="truncate font-mono text-code" title={s.source}>
          {s.source}
        </p>
      </div>
      <PluginNote plugin={s.plugin} />
      <div className="flex flex-wrap gap-2">
        <ReadOnlyButton>Edit</ReadOnlyButton>
        <ReadOnlyButton>Copy to…</ReadOnlyButton>
        <ReadOnlyButton>{s.enabled ? "Switch off" : "Switch on"}</ReadOnlyButton>
        <ReadOnlyButton variant="danger">Delete</ReadOnlyButton>
      </div>
      <p className="text-[13px] text-quiet">
        Secrets are masked; <em>Reveal</em> reads one from the config file and hides it again after {REVEAL_SECONDS}{" "}
        seconds.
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
                className="overflow-auto rounded-button bg-page p-3 font-mono text-code"
              >
                {serverJson(s)}
              </pre>
            ),
          },
        ]}
      />
    </>
  );
}

/** Where a server runs, from the transport its cells carry (`stdio` is a program on this computer), and its plugin. */
function kindOf(row: MatrixRow): string {
  for (const cell of Object.values(row.cells)) {
    const { transport, plugin } = cell.detail ?? {};
    if (typeof transport !== "string") continue;
    const where = transport === "stdio" ? "Runs on this computer" : "Remote, over HTTP";
    return typeof plugin === "string" ? `${where} · ${plugin} plugin` : where;
  }
  return "";
}

function McpAside({ matrix, name, place }: { matrix: Matrix; name: string; place: string }) {
  const places = placesOf(matrix, name);
  const chosen = places.find(({ column }) => column.id === place) ?? places[0];
  const key = chosen?.cell.key ?? null;
  return (
    <Aside label="Selected server" closeTo="/mcp" className="flex-[1_1_380px]">
      {chosen === undefined || key === null ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p>There is no MCP server with this name. It may have been removed.</p>
          <Link to="/mcp" className="rounded-button border border-control-edge px-3 py-1.5">
            Back to MCP servers
          </Link>
        </div>
      ) : (
        <>
          <h2 className="pr-8 font-mono text-[17px] font-medium">{name}</h2>
          {/* Keyed by the server, so a secret shown for one place is gone when another is chosen. */}
          <McpBody key={key} serverKey={key} />
        </>
      )}
    </Aside>
  );
}

/** `/mcp`, and `/mcp/$name` with that server's row open beside the matrix, read-only (SDD 13.2). */
export function McpPage({ name, place }: { name?: string; place?: string }) {
  const matrix = useQuery(mcpMatrixQuery);
  const navigate = useNavigate();
  const places = matrix.data === undefined || name === undefined ? [] : placesOf(matrix.data, name);
  const chosenId = (places.find(({ column }) => column.id === place) ?? places[0])?.column.id;

  // An address with no place, or one that is not a place of this server, is made into the one that is shown.
  useEffect(() => {
    if (name !== undefined && chosenId !== undefined && chosenId !== place) {
      void navigate({ to: "/mcp/$name", params: { name }, search: { place: chosenId }, replace: true });
    }
  }, [chosenId, place, name, navigate]);

  const data = matrix.data;
  const agents = data === undefined ? 0 : new Set(data.columns.flatMap((column) => column.agents)).size;
  return (
    <Page
      title="MCP servers"
      beta
      subtitle={
        data === undefined
          ? undefined
          : `${String(data.rows.length)} ${data.rows.length === 1 ? "server" : "servers"} configured across ${String(agents)} ${
              agents === 1 ? "agent" : "agents"
            }. Open one to see its settings.`
      }
      width={1320}
      actions={<ReadOnlyButton>Add server</ReadOnlyButton>}
    >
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
      {data !== undefined &&
        (data.rows.length === 0 ? (
          <p className="text-quiet">No MCP servers were found in the config files of your agents.</p>
        ) : (
          <div className="flex flex-wrap items-start gap-6">
            <div className="box-content min-w-0 flex-[999_1_520px] overflow-x-auto rounded-panel border border-line bg-surface">
              <MatrixTable
                matrix={data}
                noun="MCP servers"
                heading="Server"
                words={MCP_WORDS}
                linkTo={(server, column) => ({ to: "/mcp/$name", name: server, place: column })}
                selected={name === undefined ? undefined : { name, place: chosenId }}
                note={kindOf}
                noteClassName="text-[12px]"
                profiles={false}
                selectColumn
                minWidth={600}
              />
            </div>
            {name !== undefined && <McpAside matrix={data} name={name} place={chosenId ?? place ?? ""} />}
          </div>
        ))}
      <SyncGroups kind="mcp" />
    </Page>
  );
}
