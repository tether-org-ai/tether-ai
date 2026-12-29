import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { accountsQuery, destinationHint } from "../../lib/accounts";
import { agentName } from "../../lib/agents";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { describeError } from "../../lib/problem";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { BriefField } from "./brief-field";
import { AccountChoice, AmountChoice, type Amount } from "./send-choices";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";
import { useToast } from "../ui/use-toast";

/** A folder Claude Code made for a session: `<project>/.claude/worktrees/<name>`. The project is where it goes. */
const WORKTREE = /^(.+?)[/\\]\.claude[/\\]worktrees[/\\][^/\\]+[/\\]?$/;

/** Where a brief can go besides a session: `HANDOFF.md` in the project folder. */
const FILE = "file";

/**
 * Send the session to another agent as a new session there (FR-SES-11). The preview names what could not be carried over
 * (thinking, pictures, how tool calls were carried), and Undo removes the new session; the original is never changed.
 * Or hand it over with a short brief (FR-SES-12), which the same agent can take too, and which can be a file.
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
  const [amount, setAmount] = useState<Amount>("conversation");
  const [brief, setBrief] = useState<string | null>(null);
  const [starter, setStarter] = useState("");
  const [target, setTarget] = useState("");
  const [folder, setFolder] = useState<string | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [last, setLast] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Every profile of another agent: its own folders, and for Claude each Desktop account, which lists the new session.
  // A brief may stay in the same agent, whose profiles come last.
  const able = (accounts.data ?? []).filter((account) => account.takes_sessions);
  const others = able.filter((account) => account.agent !== agent);
  const choices = amount === "brief" ? [...others, ...able.filter((account) => account.agent === agent)] : others;
  const chosen = target === "" ? (choices[0]?.id ?? (amount === "brief" ? FILE : "")) : target;
  const toFile = chosen === FILE;
  const starters = (accounts.data ?? []).filter((account) => account.kind !== "desktop-account");
  const startWith = starter === "" ? (starters.find((account) => account.agent !== agent) ?? starters[0])?.id : starter;
  const project = cwd === null ? null : (WORKTREE.exec(cwd)?.[1] ?? null);
  const where = folder ?? project ?? cwd ?? "";
  const chosenAccount = choices.find((account) => account.id === chosen);
  const targetAgent = chosenAccount?.agent;
  const hint = destinationHint(chosenAccount, choices);

  const kind = amount === "brief" ? "handoff" : "transfer";

  async function preview() {
    // From a worktree the server picks the project folder itself (and checks it with git) unless a folder was chosen.
    const sent = folder ?? (project === null ? cwd : null);
    const params = {
      session: sessionKey,
      ...(toFile ? { output: "file", ...(startWith === undefined ? {} : { target: startWith }) } : { target: chosen }),
      ...(sent === null || sent === "" ? {} : { cwd: sent }),
      ...(amount === "brief" ? { text: brief ?? "" } : {}),
    };
    setBusy(true);
    setError(null);
    try {
      setLast(params);
      setPlan(await buildPlan(kind, params));
      setOpen(false);
    } catch (problem) {
      setError(describeError(problem));
    } finally {
      setBusy(false);
    }
  }

  function applied(operationId: string) {
    const there = targetAgent === undefined ? "the other agent" : agentName(targetAgent);
    const done = toFile ? "HANDOFF.md is written." : `Session sent. Reopen it in ${there} to see it.`;
    toast.show(done, "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show(toFile ? "HANDOFF.md is as it was" : "The new session is removed");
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
          setBrief(null);
          setOpen(true);
        }}
      >
        Send to another agent
      </Button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title="Send this session to another agent"
        description="A new session is made there. The original is not changed, and you see what is written first."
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
              disabled={chosen === "" || where === "" || (amount === "brief" && (brief ?? "").trim() === "")}
              onClick={() => {
                void preview();
              }}
            >
              Preview
            </Button>
          </>
        }
      >
        <AmountChoice
          value={amount}
          onChange={(value) => {
            setAmount(value);
            setTarget("");
            setError(null);
          }}
        />
        <AccountChoice label="Send to" value={chosen} accounts={choices} onChange={setTarget}>
          {amount === "brief" && <option value={FILE}>A file: HANDOFF.md in the project folder</option>}
        </AccountChoice>
        {toFile && startWith !== undefined && (
          <div className="mt-3">
            <AccountChoice label="Go on with" value={startWith} accounts={starters} onChange={setStarter} />
            <p className="mt-1 text-[13px] text-quiet">The preview shows the command that starts it with the file.</p>
          </div>
        )}
        {hint !== null && <p className="mt-1 text-[13px] text-quiet">{hint}</p>}
        {choices.length === 0 && !toFile && (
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
        {amount === "brief" && <BriefField sessionKey={sessionKey} text={brief} onChange={setBrief} />}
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
            buildPlan(kind, last)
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
