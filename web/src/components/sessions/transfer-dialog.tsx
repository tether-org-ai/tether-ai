import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { accountTitle, accountsQuery, type Account } from "../../lib/accounts";
import { agentName } from "../../lib/agents";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { describeError } from "../../lib/problem";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";
import { useToast } from "../ui/use-toast";

/** A folder Claude Code made for a session: `<project>/.claude/worktrees/<name>`. The project is where it goes. */
const WORKTREE = /^(.+?)[/\\]\.claude[/\\]worktrees[/\\][^/\\]+[/\\]?$/;

/** The agents that can take a session from another agent. */
const TARGETS = new Set(["claude", "codex"]);

/** What a choice says: the agent and where it lives there (Claude Code or Claude Desktop), the account and its e-mail. */
function targetText(account: Account): string {
  const where = account.kind === "desktop-account" ? " Desktop" : account.agent === "claude" ? " Code" : "";
  const who = account.email ? `${accountTitle(account)} · ${account.email}` : accountTitle(account);
  return `${agentName(account.agent)}${where}: ${who}`;
}

/**
 * Send the session to another agent as a new session there (FR-SES-11). The preview names what could not be carried over
 * (thinking, pictures, how tool calls were carried), and Undo removes the new session; the original is never changed.
 */
export function TransferButton({
  sessionKey,
  agent,
  cwd,
  disabledReason,
}: {
  sessionKey: string;
  /** The agent that wrote the session. */
  agent: string;
  /** Its working folder, offered as the folder there. */
  cwd: string | null;
  /** Why the button is off, or undefined when it is on. */
  disabledReason: string | undefined;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const accounts = useQuery(accountsQuery);
  const [open, setOpen] = useState(false);
  const [target, setTarget] = useState("");
  const [folder, setFolder] = useState<string | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [last, setLast] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Every profile of another agent: its own folders, and for Claude each Desktop account, which lists the new session.
  const choices = (accounts.data ?? []).filter((account) => account.agent !== agent && TARGETS.has(account.agent));
  const chosen = target === "" ? (choices[0]?.id ?? "") : target;
  const project = cwd === null ? null : (WORKTREE.exec(cwd)?.[1] ?? null);
  const where = folder ?? project ?? cwd ?? "";
  const targetAgent = choices.find((account) => account.id === chosen)?.agent;

  async function preview() {
    // From a worktree the server picks the project folder itself (and checks it with git) unless a folder was chosen.
    const sent = folder ?? (project === null ? cwd : null);
    const params = { session: sessionKey, target: chosen, ...(sent === null || sent === "" ? {} : { cwd: sent }) };
    setBusy(true);
    setError(null);
    try {
      setLast(params);
      setPlan(await buildPlan("transfer", params));
      setOpen(false);
    } catch (problem) {
      setError(describeError(problem));
    } finally {
      setBusy(false);
    }
  }

  function applied(operationId: string) {
    const there = targetAgent === undefined ? "the other agent" : agentName(targetAgent);
    toast.show(`Session sent. Reopen it in ${there} to see it.`, "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show("The new session is removed");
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
    <>
      <Button
        size="viewer"
        variant="primary"
        disabled={disabledReason !== undefined}
        title={disabledReason}
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        Send to another agent
      </Button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title="Send this session to another agent"
        description="A new session is made there from what was said. The original is not changed, and you see what is written first."
        footer={
          <>
            <Button
              variant="quiet"
              onClick={() => {
                setOpen(false);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              busy={busy}
              disabled={chosen === "" || where === ""}
              onClick={() => {
                void preview();
              }}
            >
              Preview
            </Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 text-meta font-medium">
          Send to
          <select
            value={chosen}
            onChange={(event) => {
              setTarget(event.target.value);
            }}
            className="rounded-button border border-control-edge bg-surface p-2 font-normal"
          >
            {choices.map((account) => (
              <option key={account.id} value={account.id}>
                {targetText(account)}
              </option>
            ))}
          </select>
        </label>
        {choices.length === 0 && (
          <p className="mt-2 text-quiet">There is no other agent on this computer that can take a session yet.</p>
        )}
        <div className="mt-3">
          <Field
            label="Project folder there"
            value={where}
            hint={
              project !== null && where === project
                ? "This session ran in a Claude Code worktree, so it goes to the project folder. Paths in it will point here."
                : "Paths in the session that point into its own folder will point here."
            }
            onChange={(event) => {
              setFolder(event.target.value);
            }}
          />
          {project !== null && cwd !== null && where === project && (
            <Button
              variant="quiet"
              onClick={() => {
                setFolder(cwd);
              }}
            >
              Use the worktree folder instead
            </Button>
          )}
          {project !== null && where !== project && (
            <Button
              variant="quiet"
              onClick={() => {
                setFolder(null);
              }}
            >
              Use the project folder
            </Button>
          )}
        </div>
        {error !== null && (
          <p role="alert" className="mt-2 text-danger">
            {error}
          </p>
        )}
      </Dialog>
      <PlanPreviewDialog
        plan={plan}
        onClose={() => {
          setPlan(null);
        }}
        onRebuild={() => {
          if (last !== null) {
            setBusy(true);
            buildPlan("transfer", last)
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
    </>
  );
}
