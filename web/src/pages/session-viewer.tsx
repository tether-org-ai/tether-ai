import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useRouter } from "@tanstack/react-router";
import { useContext, useState, type ReactNode } from "react";

import { AgentMark } from "../components/agent-mark";
import { PlanPreviewDialog } from "../components/changes/plan-preview-dialog";
import { ExportMenu } from "../components/sessions/export-menu";
import { ForkButton } from "../components/sessions/fork-dialog";
import { InUseTag } from "../components/sessions/in-use-tag";
import { ShareButton } from "../components/sessions/share-dialog";
import { TransferButton } from "../components/sessions/transfer-dialog";
import type { PruneChoice } from "../components/sessions/message-view";
import { Timeline } from "../components/sessions/timeline";
import { AlertsSlot } from "../components/shell/alerts-slot";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Dialog } from "../components/ui/dialog";
import { Field } from "../components/ui/field";
import { CopyButton } from "../components/ui/copy-button";
import { Panel } from "../components/ui/panel";
import { useToast } from "../components/ui/use-toast";
import { Spinner } from "../components/ui/spinner";
import { agentName } from "../lib/agents";
import { systemStatusQuery } from "../lib/auth";
import { AccountActions } from "../components/sessions/account-actions";
import { buildPlan, undoNow, type Plan } from "../lib/changes";
import { folderOf, formatCount, formatStarted, shortPath } from "../lib/format";
import { sessionQuery, useDeepLink, useMessages, type Message } from "../lib/messages";
import { ApiError, describeError } from "../lib/problem";
import { inUseQuery } from "../lib/sessions";

const SURFACE: Readonly<Record<string, string>> = { cli: "CLI", desktop: "Desktop", vscode: "VS Code" };

/** One line of the Details list: a quiet 96 px label and its value. */
function Detail({ label, mono = false, children }: { label: string; mono?: boolean; children: ReactNode }) {
  return (
    <>
      <dt className="text-quiet">{label}</dt>
      <dd className={mono ? "font-mono text-label leading-[18px] break-all" : undefined}>{children}</dd>
    </>
  );
}

/** `/sessions/$key`: one session, with its facts, the command that resumes it and its messages (SDD 13.2). */
/** A copy of the set with `id` put in, or taken out when it was there. */
function toggled(set: ReadonlySet<string>, id: string): ReadonlySet<string> {
  const next = new Set(set);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return next;
}

export function SessionViewer({ sessionKey, messageId }: { sessionKey: string; messageId?: string | undefined }) {
  const router = useRouter();
  const toast = useToast();
  const session = useQuery(sessionQuery(sessionKey));
  const messages = useMessages(sessionKey);
  const link = useDeepLink(sessionKey, messageId);
  const alerts = useContext(AlertsSlot);
  const queryClient = useQueryClient();
  const status = useQuery(systemStatusQuery);
  const inUse = useQuery(inUseQuery);
  const canWrite = status.data?.writes_enabled === true;
  /** Why a change is not offered, or undefined when it is: writes are off, or this agent does not support it. */
  function whyNot(change: "delete" | "rename" | "edit" | "fork"): string | undefined {
    if (!canWrite) return "Changing sessions is switched off on this server";
    if (session.data !== undefined && !session.data.changes.includes(change))
      return session.data.read_only_why ?? `Tether.ai can only read ${session.data.agent_name} sessions for now`;
    return undefined;
  }
  const [plan, setPlan] = useState<Plan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: string; text: string; assistant: boolean } | null>(null);
  const [lastEdit, setLastEdit] = useState<{ id: string; text: string } | null>(null);
  const [lastTitle, setLastTitle] = useState("");
  const [pruning, setPruning] = useState<{ removed: ReadonlySet<string>; shortened: ReadonlySet<string> } | null>(null);
  const [applied, setApplied] = useState<"delete" | "rename" | "fork" | "edit">("delete");

  /** Build the plan and show it. The answer is what went wrong, or null; `quiet` leaves telling it to the caller. */
  async function planChange(
    kind: "delete" | "rename" | "fork" | "edit",
    params: Record<string, unknown> = {},
    quiet = false,
  ): Promise<string | null> {
    setPlanning(true);
    try {
      setApplied(kind);
      if (typeof params.title === "string") setLastTitle(params.title);
      if (kind === "edit") setLastEdit({ id: String(params.message), text: String(params.text) });
      setPlan(await buildPlan(kind, { session: sessionKey, ...params }));
      setRenaming(null);
      setEditing(null);
      setPruning(null);
      return null;
    } catch (error) {
      if (!quiet) toast.show(describeError(error), "error");
      return describeError(error);
    } finally {
      setPlanning(false);
    }
  }

  function changed(operationId: string) {
    const label = {
      delete: ["Session deleted", "Session restored"],
      rename: ["Session renamed", "Name restored"],
      fork: ["Session forked", "Fork removed"],
      edit: ["Message changed", "Message restored"],
    }[applied];
    toast.show(label[0] ?? "", "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show(label[1] ?? "");
            },
            (error: unknown) => {
              toast.show(describeError(error), "error");
            },
          );
      },
    });
    void queryClient.invalidateQueries();
    if (applied === "delete") void router.navigate({ to: "/" });
  }

  const prune: PruneChoice | undefined =
    pruning === null
      ? undefined
      : {
          removed: pruning.removed,
          shortened: pruning.shortened,
          toggleRemoved: (id) => {
            setPruning((now) => (now === null ? now : { ...now, removed: toggled(now.removed, id) }));
          },
          toggleShortened: (id) => {
            setPruning((now) => (now === null ? now : { ...now, shortened: toggled(now.shortened, id) }));
          },
        };

  function startEdit(message: Message) {
    const text = message.blocks.flatMap((block) => (block.type === "text" ? [block.text] : []))[0] ?? "";
    setEditing({ id: message.id, text, assistant: message.role === "assistant" });
  }

  function copyLink(id: string) {
    const { href } = router.buildLocation({ to: "/sessions/$key", params: { key: sessionKey }, search: { m: id } });
    navigator.clipboard.writeText(`${window.location.origin}${href}`).then(
      () => {
        toast.show("Link to the message copied");
      },
      () => {
        toast.show("Could not copy. Select the address bar and copy it by hand.", "error");
      },
    );
  }

  if (session.isPending) {
    return (
      <div className="px-8 pt-7">
        <Spinner label="Opening the session" />
      </div>
    );
  }
  if (session.isError) {
    const gone = session.error instanceof ApiError && session.error.status === 404;
    return (
      <div role="alert" className="flex flex-col items-start gap-3 px-8 pt-7">
        <h1 className="font-display text-page-title font-semibold">
          {gone ? "Session not found" : "The session could not be opened"}
        </h1>
        <p className="text-quiet">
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
          <Link
            to="/"
            className="inline-flex h-10 items-center rounded-button border border-control-edge bg-surface px-4 font-medium"
          >
            Back to sessions
          </Link>
        </div>
      </div>
    );
  }

  const s = session.data;
  const agent = agentName(s.agent) === s.agent ? s.agent_name : agentName(s.agent);
  const account = s.account_name ?? s.account_email;
  const surfaces = s.listed_in.length > 0 ? [...s.surfaces, "desktop"] : s.surfaces; // a Desktop folder lists it
  const alsoIn = [...new Set(surfaces)]
    .filter((surface) => surface !== s.started_in)
    .map((surface) => `${agent} ${SURFACE[surface] ?? surface}`);
  const stored = s.sources[0]?.path;
  return (
    <div className="flex h-full flex-col">
      <header className="flex shrink-0 flex-col gap-[14px] border-b border-line bg-surface px-8 pt-6 pb-5">
        <Link to="/" className="w-fit text-[13px] text-quiet hover:underline">
          Sessions
        </Link>
        <div className="flex flex-wrap items-start gap-4">
          <div className="min-w-[420px] flex-1">
            <h1 className="font-display text-viewer-title font-semibold">{s.title ?? "Untitled session"}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-quiet">
              <span className="inline-flex items-center gap-2 text-ink">
                <AgentMark agent={s.agent} className="rounded-[3px]" />
                {agent}
              </span>
              {account !== null && <span>{account}</span>}
              {s.cwd !== null && (
                <span title={s.cwd} className="font-mono text-code">
                  {shortPath(s.cwd)}
                </span>
              )}
              <span>
                {formatCount(s.message_count)} {s.message_count === 1 ? "message" : "messages"}
              </span>
              <span>Started {formatStarted(s.created_at)}</span>
              {(inUse.data?.has(sessionKey) ?? s.live) && <InUseTag />}
              {s.archived && <Badge tone="neutral">Archived</Badge>}
              {s.shared_by != null && (
                <Badge tone="neutral">
                  Shared by {s.shared_by}
                  {s.shared_at == null ? "" : `, ${formatStarted(s.shared_at)}`}
                </Badge>
              )}
            </div>
            {s.read_only_why != null && <p className="mt-2 text-[13px] text-quiet">{s.read_only_why}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            <ExportMenu sessionKey={sessionKey} />
            <Button
              size="viewer"
              disabled={whyNot("rename") !== undefined}
              title={whyNot("rename")}
              onClick={() => {
                setRenaming(s.title ?? "");
              }}
            >
              Rename
            </Button>
            <ShareButton sessionKey={sessionKey} />
            <ForkButton
              title={s.title}
              cwd={s.cwd}
              disabledReason={whyNot("fork")}
              onPreview={(params) => planChange("fork", params, true)}
            />
            <Button
              size="viewer"
              disabled={whyNot("fork") !== undefined}
              title={whyNot("fork") ?? "Choose messages to leave out, then fork"}
              onClick={() => {
                setPruning(pruning === null ? { removed: new Set(), shortened: new Set() } : null);
              }}
            >
              {pruning === null ? "Prune…" : "Stop pruning"}
            </Button>
            <Button
              size="viewer"
              variant="danger"
              disabled={whyNot("delete") !== undefined}
              busy={planning}
              title={whyNot("delete")}
              onClick={() => void planChange("delete")}
            >
              Delete
            </Button>
            <AccountActions
              sessionKey={sessionKey}
              listedIn={s.listed_in}
              disabledReason={canWrite ? undefined : "Changing sessions is switched off on this server"}
            />
            <TransferButton
              sessionKey={sessionKey}
              agent={s.agent}
              cwd={s.cwd}
              disabledReason={canWrite ? undefined : "Changing sessions is switched off on this server"}
            />
          </div>
        </div>
      </header>
      <div className="flex min-h-0 flex-1 flex-wrap items-start gap-6 overflow-y-auto px-8 pt-6">
        {/* h-full: this row wraps, so without it the column would be as tall as every message and nothing would scroll. */}
        <section aria-label="Conversation" className="flex h-full min-h-0 min-w-0 flex-[999_1_520px] flex-col gap-3">
          <div className="empty:hidden">{alerts}</div>
          {link.state === "missing" && (
            <p role="status" className="rounded-button border border-line bg-surface px-3 py-2 text-body">
              That message is not on this session&apos;s main path. It may be on a branch that is not shown here.
            </p>
          )}
          {link.state === "failed" && (
            <p role="alert" className="text-body text-danger">
              {describeError(link.error)}
            </p>
          )}
          {pruning !== null && (
            <div
              role="status"
              className="flex flex-wrap items-center gap-3 rounded-button border border-line bg-surface px-3 py-2 text-body"
            >
              <span className="flex-1">
                Tick what the fork leaves out: {formatCount(pruning.removed.size)}{" "}
                {pruning.removed.size === 1 ? "message" : "messages"} removed, {formatCount(pruning.shortened.size)}{" "}
                {pruning.shortened.size === 1 ? "output" : "outputs"} shortened. The original is not changed.
              </span>
              <Button
                variant="primary"
                size="sm"
                busy={planning}
                disabled={pruning.removed.size === 0 && pruning.shortened.size === 0}
                onClick={() => {
                  void planChange("fork", { remove: [...pruning.removed], trim_outputs: [...pruning.shortened] });
                }}
              >
                Preview the fork
              </Button>
            </div>
          )}
          {messages.isPending && <Spinner label="Loading messages" />}
          {messages.firstPageError !== null && (
            <div role="alert" className="flex items-center gap-3 text-danger">
              <p>{describeError(messages.firstPageError)}</p>
              <Button onClick={messages.retryFirstPage}>Try again</Button>
            </div>
          )}
          {messages.total === 0 && <p className="text-quiet">This session has no messages.</p>}
          {messages.total !== undefined && messages.total > 0 && (
            <Timeline
              key={sessionKey}
              startAtEnd={messageId === undefined}
              total={messages.total}
              at={messages.at}
              want={messages.want}
              speaker={agent}
              highlightId={link.state === "found" ? messageId : undefined}
              scrollTo={link.state === "found" ? link.index : undefined}
              onCopyLink={copyLink}
              onEdit={whyNot("edit") === undefined ? startEdit : undefined}
              prune={prune}
            />
          )}
        </section>
        <aside aria-label="Session details" className="flex flex-[1_1_280px] flex-col gap-4 pb-10">
          {s.resume_command !== null && (
            <Panel className="flex flex-col gap-[10px] p-4">
              <h2 className="text-[15px] font-semibold">Resume in {agent}</h2>
              <div className="flex items-center gap-2 rounded-button bg-night py-2 pr-2 pl-3 text-rail-bright">
                <code className="min-w-0 flex-1 truncate font-mono text-code select-all">{s.resume_command}</code>
                <CopyButton compact text={s.resume_command} label="Copy the resume command" />
              </div>
            </Panel>
          )}
          <Panel className="p-4">
            <h2 className="mb-3 text-[15px] font-semibold">Details</h2>
            <dl className="grid grid-cols-[96px_minmax(0,1fr)] gap-x-3 gap-y-[10px] text-[13px]">
              {account !== null && (
                <Detail label="Account">
                  {account}
                  {s.account_email !== null && s.account_email !== account && (
                    <>
                      <br />
                      <span className="text-quiet">{s.account_email}</span>
                    </>
                  )}
                </Detail>
              )}
              {s.history_profiles.length > 0 && (
                <Detail label="Profiles">
                  {s.history_profiles.map(folderOf).join(", ")}
                  <br />
                  <span className="text-quiet">One shared history</span>
                </Detail>
              )}
              {s.models.length > 0 && <Detail label="Model">{s.models.join(", ")}</Detail>}
              {alsoIn.length > 0 && <Detail label="Also in">{alsoIn.join(", ")}</Detail>}
              {stored !== undefined && (
                <Detail label="Stored at" mono>
                  {shortPath(stored)}
                </Detail>
              )}
            </dl>
          </Panel>
        </aside>
      </div>
      <Dialog
        open={renaming !== null}
        onOpenChange={(open) => {
          if (!open) setRenaming(null);
        }}
        title="Rename this session"
        footer={
          <>
            <Button
              variant="quiet"
              onClick={() => {
                setRenaming(null);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              busy={planning}
              disabled={(renaming ?? "").trim() === ""}
              onClick={() => void planChange("rename", { title: renaming })}
            >
              Preview
            </Button>
          </>
        }
      >
        <Field
          label="Name"
          value={renaming ?? ""}
          onChange={(event) => {
            setRenaming(event.target.value);
          }}
        />
      </Dialog>
      <Dialog
        open={editing !== null}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
        title="Edit this message"
        description={
          editing?.assistant === true
            ? "This is something the assistant said. It will read the new words as its own."
            : "Only the words change. You will see what is written before it is."
        }
        footer={
          <>
            <Button
              variant="quiet"
              onClick={() => {
                setEditing(null);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              busy={planning}
              disabled={(editing?.text ?? "").trim() === ""}
              onClick={() => void planChange("edit", { message: editing?.id, text: editing?.text })}
            >
              Preview
            </Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 text-meta font-medium">
          Text
          <textarea
            value={editing?.text ?? ""}
            rows={8}
            onChange={(event) => {
              setEditing((current) => (current === null ? null : { ...current, text: event.target.value }));
            }}
            className="rounded-button border border-control-edge bg-surface p-3 text-panel font-normal"
          />
        </label>
      </Dialog>
      <PlanPreviewDialog
        plan={plan}
        onClose={() => {
          setPlan(null);
        }}
        onRebuild={() =>
          void planChange(
            applied,
            applied === "rename"
              ? { title: lastTitle }
              : applied === "edit" && lastEdit !== null
                ? { message: lastEdit.id, text: lastEdit.text }
                : {},
          )
        }
        onApplied={changed}
      />
    </div>
  );
}
