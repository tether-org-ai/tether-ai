import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";

import { AgentMark } from "../components/agent-mark";
import { PlanPreviewDialog } from "../components/changes/plan-preview-dialog";
import { ExportMenu } from "../components/sessions/export-menu";
import { Timeline } from "../components/sessions/timeline";
import { Banner } from "../components/ui/banner";
import { Button } from "../components/ui/button";
import { CopyButton } from "../components/ui/copy-button";
import { Field } from "../components/ui/field";
import { Panel } from "../components/ui/panel";
import { Spinner } from "../components/ui/spinner";
import { useToast } from "../components/ui/use-toast";
import { accountsQuery, destinationHint, destinationText } from "../lib/accounts";
import { agentName } from "../lib/agents";
import { systemStatusQuery } from "../lib/auth";
import { buildPlan, undoNow, type Plan } from "../lib/changes";
import { formatCount, formatStarted } from "../lib/format";
import { useMessages } from "../lib/messages";
import { describeError } from "../lib/problem";
import { clonesQuery, cloneStateText, packageQuery } from "../lib/sharing";

/**
 * `/packages/$id`: a `.tether` file someone sent, opened but not added to any agent (FR-SHR-03 to FR-SHR-05). It says who
 * shared it, shows the repository and where it is on this computer, lets the person read the whole session, and adds it
 * to an agent through the usual preview and undo.
 */
export function PackagePage({ id }: { id: string }) {
  const info = useQuery(packageQuery(id));
  const clones = useQuery(clonesQuery(id));
  const accounts = useQuery(accountsQuery);
  const status = useQuery(systemStatusQuery);
  const messages = useMessages(id, "package");
  const toast = useToast();
  const queryClient = useQueryClient();
  const [folder, setFolder] = useState<string | null>(null);
  const [target, setTarget] = useState("");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [last, setLast] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (info.isPending) return <Spinner label="Opening the package" />;
  if (info.isError) {
    return (
      <div className="flex flex-col items-start gap-3 px-8 pt-7">
        <p role="alert" className="text-danger">
          {describeError(info.error)}
        </p>
        <Link to="/" className="text-[13px] text-quiet hover:underline">
          Back to sessions
        </Link>
      </div>
    );
  }
  const { manifest } = info.data;
  const agent = agentName(manifest.source.agent);
  const canWrite = status.data?.writes_enabled === true;
  // The agent that wrote the session first: the same agent takes it back as it was, another one as a conversation.
  const profiles = (accounts.data ?? [])
    .filter((account) => account.agent === "claude" || account.agent === "codex")
    .sort((a, b) => Number(b.agent === manifest.source.agent) - Number(a.agent === manifest.source.agent));
  const chosenTarget = target === "" ? (profiles[0]?.id ?? "") : target;
  const hint = destinationHint(
    profiles.find((account) => account.id === chosenTarget),
    profiles,
  );
  const found = clones.data?.clones ?? [];
  const suggested = found[0]?.path;
  const chosenFolder = folder ?? suggested ?? manifest.cwd ?? "";
  const message = manifest.note ?? null;

  async function preview() {
    const params = { package: id, target: chosenTarget, cwd: chosenFolder };
    setBusy(true);
    setError(null);
    try {
      setLast(params);
      setPlan(await buildPlan("import", params));
    } catch (problem) {
      setError(describeError(problem));
    } finally {
      setBusy(false);
    }
  }

  function applied(operationId: string) {
    toast.show("Session added", "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show("Session removed again");
            },
            (problem: unknown) => {
              toast.show(describeError(problem), "error");
            },
          );
      },
    });
    void queryClient.invalidateQueries();
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex shrink-0 flex-col gap-[14px] border-b border-line bg-surface px-8 pt-6 pb-5">
        <Link to="/" className="w-fit text-[13px] text-quiet hover:underline">
          Sessions
        </Link>
        <div className="flex flex-wrap items-start gap-4">
          <div className="min-w-[420px] flex-1">
            <h1 className="font-display text-viewer-title font-semibold">{manifest.title ?? "Untitled session"}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-quiet">
              <span>
                Shared by <span className="text-ink">{manifest.shared_by}</span>, {formatStarted(manifest.shared_at)}
              </span>
              <span className="inline-flex items-center gap-2 text-ink">
                <AgentMark agent={manifest.source.agent} className="rounded-[3px]" />
                {agent}
              </span>
              <span>{formatCount(manifest.counts.messages ?? 0)} messages</span>
              {manifest.redactions > 0 && <span>{formatCount(manifest.redactions)} values hidden by the sharer</span>}
            </div>
          </div>
          <ExportMenu sessionKey={id} source="package" />
        </div>
        <Banner tone="caution" icon={null}>
          Not added to any agent yet. This is a copy to read first; nothing of {agent} has changed.
        </Banner>
      </header>
      <div className="flex min-h-0 flex-1 flex-wrap items-start gap-6 overflow-y-auto px-8 pt-6">
        <section aria-label="Conversation" className="flex h-full min-h-0 min-w-0 flex-[999_1_520px] flex-col gap-3">
          {messages.isPending && <Spinner label="Loading messages" />}
          {messages.firstPageError !== null && (
            <p role="alert" className="text-danger">
              {describeError(messages.firstPageError)}
            </p>
          )}
          {messages.total !== undefined && messages.total > 0 && (
            <Timeline total={messages.total} at={messages.at} want={messages.want} speaker={agent} />
          )}
        </section>
        <aside aria-label="Package details" className="flex flex-[1_1_320px] flex-col gap-4 pb-10">
          {message !== null && (
            <Panel className="p-4">
              <h2 className="mb-2 text-[15px] font-semibold">A note from {manifest.shared_by}</h2>
              <p className="whitespace-pre-wrap">{message}</p>
            </Panel>
          )}
          <Panel className="flex flex-col gap-3 p-4">
            <h2 className="text-[15px] font-semibold">Repository</h2>
            {manifest.repo === undefined || manifest.repo === null ? (
              <p className="text-quiet">
                The sharer&apos;s folder was not a git repository, so there is none to match.
              </p>
            ) : (
              <>
                <p>
                  <span className="font-mono text-code">{manifest.repo.remote_key}</span> at{" "}
                  <span className="font-mono text-code">{manifest.repo.commit.slice(0, 10)}</span>
                  {manifest.repo.dirty ? ", with changes that were not committed" : ""}
                </p>
                {clones.isPending && <Spinner label="Looking for your copy" />}
                {clones.isSuccess && found.length === 0 && (
                  <p className="text-quiet">
                    No copy of it was found in the folders Tether.ai looks in. Choose a folder below.
                  </p>
                )}
                <ul className="flex flex-col gap-3">
                  {found.map((clone) => (
                    <li key={clone.path} className="flex flex-col gap-1">
                      <label className="flex items-start gap-2">
                        <input
                          type="radio"
                          name="clone"
                          checked={chosenFolder === clone.path}
                          onChange={() => {
                            setFolder(clone.path);
                          }}
                        />
                        <span className="min-w-0">
                          <span className="block truncate font-mono text-code" title={clone.path}>
                            {clone.path}
                          </span>
                          <span className="text-quiet">{cloneStateText(clone.state)}</span>
                        </span>
                      </label>
                      {clone.command != null && (
                        <div className="flex items-center gap-2 rounded-button bg-night py-2 pr-2 pl-3 text-rail-bright">
                          <code className="min-w-0 flex-1 truncate font-mono text-code select-all">
                            {clone.command}
                          </code>
                          <CopyButton compact text={clone.command} label="Copy the git command" />
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
                <p className="text-quiet">
                  Tether.ai only looks. It never changes your repository: run the command yourself.
                </p>
              </>
            )}
          </Panel>
          <Panel className="flex flex-col gap-3 p-4">
            <h2 className="text-[15px] font-semibold">Add it to an agent</h2>
            <Field
              label="Your folder for this project"
              value={chosenFolder}
              hint="Paths in the session that point into the sharer's folder will point here."
              onChange={(event) => {
                setFolder(event.target.value);
              }}
            />
            <label className="flex flex-col gap-1 text-meta font-medium">
              Add to
              <select
                value={chosenTarget}
                onChange={(event) => {
                  setTarget(event.target.value);
                }}
                className="rounded-button border border-control-edge bg-surface p-2 font-normal"
              >
                {profiles.map((account) => (
                  <option key={account.id} value={account.id}>
                    {destinationText(account)}
                  </option>
                ))}
              </select>
            </label>
            {hint !== null && <p className="text-[13px] text-quiet">{hint}</p>}
            {profiles.length === 0 && (
              <p className="text-quiet">No Claude Code or Codex folder was found on this computer to add it to.</p>
            )}
            <Button
              variant="primary"
              busy={busy}
              disabled={!canWrite || chosenTarget === "" || chosenFolder === ""}
              title={canWrite ? undefined : "Changing agent files is switched off on this server"}
              onClick={() => {
                void preview();
              }}
            >
              Preview
            </Button>
            {error !== null && (
              <p role="alert" className="text-danger">
                {error}
              </p>
            )}
          </Panel>
        </aside>
      </div>
      <PlanPreviewDialog
        plan={plan}
        onClose={() => {
          setPlan(null);
        }}
        onRebuild={() => {
          if (last !== null) {
            setBusy(true);
            buildPlan("import", last)
              .then(setPlan)
              .catch((problem: unknown) => {
                toast.show(describeError(problem), "error");
              })
              .finally(() => {
                setBusy(false);
              });
          }
        }}
        onApplied={applied}
      />
    </div>
  );
}
