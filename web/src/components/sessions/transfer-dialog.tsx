import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { accountTitle, accountsQuery } from "../../lib/accounts";
import { agentName } from "../../lib/agents";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { describeError } from "../../lib/problem";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";
import { useToast } from "../ui/use-toast";

/** The agents that can take a session from another agent. */
const TARGETS = new Set(["claude", "codex"]);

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

  const choices = (accounts.data ?? []).filter(
    (account) => account.kind === "config-dir" && account.agent !== agent && TARGETS.has(account.agent),
  );
  const chosen = target === "" ? (choices[0]?.id ?? "") : target;
  const where = folder ?? cwd ?? "";

  async function preview() {
    const params = { session: sessionKey, target: chosen, ...(where === "" ? {} : { cwd: where }) };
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
    toast.show("Session sent", "info", {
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
                {agentName(account.agent)}: {accountTitle(account)}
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
            hint="Paths in the session that point into its own folder will point here."
            onChange={(event) => {
              setFolder(event.target.value);
            }}
          />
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
