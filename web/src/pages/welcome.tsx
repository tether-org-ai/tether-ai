import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { AlertTriangle } from "lucide-react";

import { AgentMark } from "../components/agent-mark";
import { LabelEditor } from "../components/accounts/label-editor";
import { Badge } from "../components/ui/badge";
import { Spinner } from "../components/ui/spinner";
import { accountsQuery, kindText } from "../lib/accounts";
import { systemStatusQuery } from "../lib/auth";
import type { components } from "../api/schema";
import { formatCount } from "../lib/format";
import { describeError } from "../lib/problem";

type Adapter = components["schemas"]["AdapterStatus"];

const VERSION_TEXT: Record<Adapter["version_status"], { label: string; tone: "ok" | "warn" | "neutral" }> = {
  tested: { label: "Tested version", tone: "ok" },
  newer: { label: "Newer than tested", tone: "warn" },
  older: { label: "Older than tested", tone: "warn" },
  unknown: { label: "Version unknown", tone: "neutral" },
};

function AgentRow({ adapter }: { adapter: Adapter }) {
  const found = adapter.profiles > 0;
  const version = VERSION_TEXT[adapter.version_status];
  return (
    <li className="flex flex-col gap-1 rounded-lg border border-border bg-surface p-3">
      <div className="flex flex-wrap items-center gap-2">
        <AgentMark agent={adapter.id} className="size-5" />
        <h3 className="text-base font-semibold">{adapter.name}</h3>
        {found ? (
          <Badge tone="ok">{`Found: ${String(adapter.profiles)} ${adapter.profiles === 1 ? "profile" : "profiles"}`}</Badge>
        ) : (
          <Badge>Not found on this machine</Badge>
        )}
        {adapter.version !== null && <span className="text-sm text-muted">{adapter.version}</span>}
        {found && <Badge tone={version.tone}>{version.label}</Badge>}
      </div>
      {adapter.warnings.map((warning) => (
        <p key={warning} className="flex items-start gap-2 text-sm text-warn">
          <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          {warning}
        </p>
      ))}
    </li>
  );
}

/** `/welcome`: the first screen after setup. What was found, where, what to name, and what needs attention. */
export function WelcomePage() {
  const status = useQuery(systemStatusQuery);
  const accounts = useQuery(accountsQuery);
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-xl font-semibold">Welcome to Tether.ai</h1>
        <p className="text-sm text-muted">
          This is what Tether.ai found on this machine. In this version it only reads your agents&rsquo; files: nothing
          is changed, moved or deleted.
        </p>
      </header>

      {status.isPending && <Spinner label="Looking for your agents" />}
      {status.isError && (
        <p role="alert" className="text-danger">
          {describeError(status.error)}
        </p>
      )}
      {status.isSuccess && (
        <>
          <p aria-live="polite" className="text-sm">
            {status.data.index.scan?.running === true ? (
              <Spinner label={`Reading sessions: ${formatCount(status.data.index.sessions)} so far`} />
            ) : (
              <>
                <strong>{formatCount(status.data.index.sessions)}</strong>{" "}
                {status.data.index.sessions === 1 ? "session" : "sessions"} in{" "}
                <strong>{formatCount(status.data.index.profiles)}</strong>{" "}
                {status.data.index.profiles === 1 ? "profile" : "profiles"}.
              </>
            )}
          </p>

          <section aria-labelledby="agents-heading" className="flex flex-col gap-3">
            <h2 id="agents-heading" className="text-lg font-semibold">
              Agents
            </h2>
            {status.data.adapters.length === 0 ? (
              <p className="text-muted">No agents are set up in this version of Tether.ai.</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {status.data.adapters.map((adapter) => (
                  <AgentRow key={adapter.id} adapter={adapter} />
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="warnings-heading" className="flex flex-col gap-2">
            <h2 id="warnings-heading" className="text-lg font-semibold">
              Needs your attention
            </h2>
            {status.data.warnings.length === 0 ? (
              <p className="text-sm text-muted">Nothing. Everything that was found can be read.</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {status.data.warnings.map((warning) => (
                  <li
                    key={`${warning.code}:${warning.agent ?? ""}:${warning.message}`}
                    className="flex items-start gap-2 text-sm text-warn"
                  >
                    <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                    <span>{warning.message}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      <section aria-labelledby="profiles-heading" className="flex flex-col gap-3">
        <h2 id="profiles-heading" className="text-lg font-semibold">
          Profiles
        </h2>
        <p className="text-sm text-muted">
          Give each profile a name you will recognise, such as &ldquo;work&rdquo;. You can change it any time on the{" "}
          <Link to="/accounts" className="text-accent underline">
            Accounts
          </Link>{" "}
          screen.
        </p>
        {accounts.isPending && <Spinner label="Reading the profiles" />}
        {accounts.isError && (
          <p role="alert" className="text-danger">
            {describeError(accounts.error)}
          </p>
        )}
        {accounts.isSuccess &&
          (accounts.data.length === 0 ? (
            <p className="text-muted">No agent profiles were found on this machine.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {accounts.data.map((account) => (
                <li key={account.id} className="flex flex-col gap-1 rounded-lg border border-border bg-surface p-3">
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <AgentMark agent={account.agent} />
                    <strong>{account.agent_name}</strong>
                    <span className="text-muted">{kindText(account.kind)}</span>
                    {account.email !== null && <span className="text-muted">{account.email}</span>}
                  </div>
                  <div className="font-mono text-xs break-all text-muted">{account.root}</div>
                  <LabelEditor account={account} />
                </li>
              ))}
            </ul>
          ))}
      </section>

      <div>
        <Link
          to="/"
          className="inline-flex h-9 items-center rounded-md bg-accent px-4 text-sm font-medium text-accent-text hover:opacity-90"
        >
          Go to your sessions
        </Link>
      </div>
    </div>
  );
}
