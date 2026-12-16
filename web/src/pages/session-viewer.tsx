import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "@tanstack/react-router";

import { AgentMark } from "../components/agent-mark";
import { Timeline } from "../components/sessions/timeline";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { CopyButton } from "../components/ui/copy-button";
import { Spinner } from "../components/ui/spinner";
import { agentName } from "../lib/agents";
import { formatBytes, formatCount, formatMoment, projectName, relativeTime } from "../lib/format";
import { sessionQuery, useMessages } from "../lib/messages";
import { ApiError, describeError } from "../lib/problem";

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="truncate">{children}</dd>
    </div>
  );
}

/** `/sessions/$key`: one session, with its facts, the command that resumes it and its messages (SDD 13.2). */
export function SessionViewer({ sessionKey }: { sessionKey: string }) {
  const session = useQuery(sessionQuery(sessionKey));
  const messages = useMessages(sessionKey);

  if (session.isPending) return <Spinner label="Opening the session" />;
  if (session.isError) {
    const gone = session.error instanceof ApiError && session.error.status === 404;
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <h1 className="text-xl font-semibold">{gone ? "Session not found" : "The session could not be opened"}</h1>
        <p className="text-muted">
          {gone
            ? "There is no session with this link. It may have been deleted, or it is not in the index yet."
            : describeError(session.error)}
        </p>
        <div className="flex gap-2">
          {!gone && (
            <Button
              onClick={() => {
                void session.refetch();
              }}
            >
              Try again
            </Button>
          )}
          <Link to="/" className="inline-flex items-center rounded-md border border-border px-3 py-1.5 text-sm">
            Back to sessions
          </Link>
        </div>
      </div>
    );
  }

  const s = session.data;
  const account = s.account_email ?? s.account_name ?? s.profile_label;
  return (
    <div className="flex h-full flex-col gap-4">
      <header className="flex flex-col gap-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm">
              <Link to="/" className="text-muted hover:underline">
                Sessions
              </Link>
            </p>
            <h1 className="truncate text-xl font-semibold">{s.title ?? "Untitled session"}</h1>
          </div>
          <div className="flex items-center gap-2">
            {s.archived && <Badge tone="neutral">Archived</Badge>}
            {s.live && <Badge tone="ok">Live</Badge>}
          </div>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-4">
          <Fact label="Agent">
            <span className="inline-flex items-center gap-2">
              <AgentMark agent={s.agent} />
              {agentName(s.agent) === s.agent ? s.agent_name : agentName(s.agent)}
            </span>
          </Fact>
          <Fact label="Account">{account ?? "—"}</Fact>
          <Fact label="Project">
            <span title={s.cwd ?? undefined}>{projectName(s.cwd) || "—"}</span>
          </Fact>
          <Fact label="Last active">
            <span title={formatMoment(s.updated_at)}>{relativeTime(s.updated_at)}</span>
          </Fact>
          <Fact label="Messages">{formatCount(s.message_count)}</Fact>
          <Fact label="Size">{formatBytes(s.size_bytes)}</Fact>
          <Fact label="Tokens">{s.est_tokens === null ? "—" : `about ${formatCount(s.est_tokens)}`}</Fact>
          <Fact label="Started in">{s.started_in}</Fact>
        </dl>
        {s.cwd !== null && <p className="truncate font-mono text-xs text-muted">{s.cwd}</p>}
        {s.resume_command !== null && (
          <div className="flex items-center gap-2 rounded-md border border-border bg-surface-2 px-3 py-2">
            <span className="text-sm text-muted">Resume</span>
            <code className="min-w-0 flex-1 truncate font-mono text-sm select-all">{s.resume_command}</code>
            <CopyButton text={s.resume_command} label="Copy the resume command" />
          </div>
        )}
      </header>
      {messages.isPending && <Spinner label="Loading messages" />}
      {messages.firstPageError !== null && (
        <div role="alert" className="flex items-center gap-3 text-danger">
          <p>{describeError(messages.firstPageError)}</p>
          <Button onClick={messages.retryFirstPage}>Try again</Button>
        </div>
      )}
      {messages.total === 0 && <p className="text-muted">This session has no messages.</p>}
      {messages.total !== undefined && messages.total > 0 && (
        <Timeline total={messages.total} at={messages.at} want={messages.want} />
      )}
    </div>
  );
}
