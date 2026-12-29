import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { accountsQuery, destinationHint } from "../../lib/accounts";
import { applyBatch, prepareBatch, undoBatch, type Batch, type BatchItem } from "../../lib/batches";
import { formatBytes } from "../../lib/format";
import { describeError } from "../../lib/problem";
import type { SessionSummary } from "../../lib/sessions";
import { Button } from "../ui/button";
import { CopyButton } from "../ui/copy-button";
import { Dialog } from "../ui/dialog";
import { useToast } from "../ui/use-toast";
import { AccountChoice, AmountChoice, type Amount } from "./send-choices";

const count = (n: number) => (n === 1 ? "1 session" : `${String(n)} sessions`);

const TEXT = {
  choose: ["Send these sessions to another agent", "Each becomes a new session there. The originals are not changed."],
  check: [
    "Check what will be sent",
    "Nothing has been changed yet. A session that cannot be sent does not stop the rest.",
  ],
  done: ["What was sent", "Each session on its own. After you close this, you can undo all of it for 5 seconds."],
} as const;

/** One session: what will happen to it, then what did. The words say it; the colour only helps. */
function ItemLine({ item, applied }: { item: BatchItem; applied: boolean }) {
  const [word, tone] =
    item.problem !== null
      ? [applied ? "Not sent" : "Left out", "text-danger-fg"]
      : [applied ? "Sent" : "Will be sent", applied ? "text-success-fg" : "text-quiet"];
  return (
    <li className="rounded-button border border-line px-3 py-2">
      <div className="flex items-baseline gap-2">
        <span className="min-w-0 flex-1 truncate font-medium">{item.title}</span>
        <span className={`shrink-0 text-label font-medium ${tone}`}>{word}</span>
      </div>
      {item.problem !== null && <p className="text-meta text-quiet">{item.problem}</p>}
      {!applied &&
        item.problem === null &&
        item.cautions.map((caution) => (
          <p key={caution} className="text-meta text-quiet">
            <strong className="font-medium text-caution-fg">Check first: </strong>
            {caution}
          </p>
        ))}
      {applied && item.next_command !== null && (
        <div className="mt-1 flex items-center gap-2">
          <code className="min-w-0 flex-1 truncate font-mono text-meta" title={item.next_command}>
            {item.next_command}
          </code>
          <CopyButton compact text={item.next_command} label={`Copy the command for ${item.title}`} />
        </div>
      )}
    </li>
  );
}

/** Send the ticked sessions, whole or as a short brief: choose, check, and see how each one went (SDD 8.9). */
export function SendManyButton({
  chosen,
  disabledReason,
}: {
  chosen: readonly SessionSummary[];
  disabledReason: string | undefined;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const accounts = useQuery(accountsQuery);
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState<Amount>("conversation");
  const [target, setTarget] = useState("");
  const [batch, setBatch] = useState<Batch | null>(null);
  const [doing, setDoing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // A whole conversation goes to another agent than its own, so an agent is offered when it is new to one of them.
  const choices = (accounts.data ?? []).filter(
    (account) =>
      account.takes_sessions && (amount === "brief" || chosen.some((session) => session.agent !== account.agent)),
  );
  const to = target === "" ? (choices[0]?.id ?? "") : target;
  const hint = destinationHint(
    choices.find((account) => account.id === to),
    choices,
  );
  const step = batch === null ? "choose" : batch.applied ? "done" : "check";
  const ready = batch?.items.filter((item) => item.problem === null).length ?? 0;
  const notes = [...new Set(batch?.items.flatMap((item) => (item.problem === null ? item.warnings : [])))];

  async function run(first: string, work: (report: (progress: number, message: string) => void) => Promise<Batch>) {
    setDoing(first);
    setError(null);
    try {
      setBatch(
        await work((_progress, message) => {
          if (message !== "") setDoing(message);
        }),
      );
    } catch (problem) {
      setError(describeError(problem));
    } finally {
      setDoing(null);
    }
  }

  async function undo(id: string) {
    try {
      const { undone, failed } = await undoBatch(id);
      const [stays] = failed;
      if (stays === undefined) toast.show(undone === 1 ? "The new session is removed" : "The new sessions are removed");
      else toast.show(`${String(failed.length)} of the new sessions stay. ${stays.problem}`, "error");
    } catch (problem) {
      toast.show(describeError(problem), "error");
    }
    void queryClient.invalidateQueries();
  }

  function close() {
    setOpen(false);
    if (batch?.applied !== true) return;
    if (ready > 0) {
      toast.show(`${count(ready)} sent`, "info", { label: "Undo", onClick: () => void undo(batch.id) });
    }
    void queryClient.invalidateQueries();
  }

  const [title, description] = TEXT[step];
  return (
    <>
      <Button
        size="sm"
        variant="primary"
        disabled={disabledReason !== undefined}
        title={disabledReason}
        onClick={() => {
          setBatch(null);
          setError(null);
          setOpen(true);
        }}
      >
        Send to another agent
      </Button>
      <Dialog
        open={open}
        onOpenChange={(next) => {
          if (!next && doing === null) close();
        }}
        title={title}
        description={description}
        className="w-[min(40rem,94vw)]"
        footer={
          step === "done" ? (
            <Button variant="primary" onClick={close}>
              Close
            </Button>
          ) : (
            <>
              <Button
                variant="quiet"
                disabled={doing !== null}
                onClick={() => {
                  if (step === "choose") setOpen(false);
                  else setBatch(null);
                }}
              >
                {step === "choose" ? "Cancel" : "Back"}
              </Button>
              {batch === null ? (
                <Button
                  variant="primary"
                  busy={doing !== null}
                  disabled={to === ""}
                  onClick={() =>
                    void run("Looking at the sessions", (report) =>
                      prepareBatch(
                        amount === "brief" ? "handoff" : "transfer",
                        chosen.map((session) => session.key),
                        to,
                        report,
                      ),
                    )
                  }
                >
                  Preview
                </Button>
              ) : (
                <Button
                  variant="primary"
                  busy={doing !== null}
                  disabled={ready === 0}
                  onClick={() => void run("Sending", (report) => applyBatch(batch.id, report))}
                >
                  Send {count(ready)}
                </Button>
              )}
            </>
          )
        }
      >
        {batch === null ? (
          <>
            <AmountChoice
              value={amount}
              onChange={(value) => {
                setAmount(value);
                setTarget("");
                setError(null);
              }}
            />
            {choices.length === 0 ? (
              <p className="text-quiet">There is no other agent on this computer that can take a session yet.</p>
            ) : (
              <AccountChoice label="Send to" value={to} accounts={choices} onChange={setTarget} />
            )}
            {hint !== null && <p className="mt-1 text-[13px] text-quiet">{hint}</p>}
            <p className="mt-3 text-meta text-quiet">
              Each session keeps its project folder.
              {amount === "brief" && " The briefs are made by rules on this computer."}
            </p>
          </>
        ) : (
          <>
            <ul aria-label="Sessions" className="flex max-h-[45vh] flex-col gap-2 overflow-auto">
              {batch.items.map((item) => (
                <ItemLine key={item.session} item={item} applied={batch.applied} />
              ))}
            </ul>
            {!batch.applied && batch.snapshot_bytes > 0 && (
              <p className="mt-3 text-meta text-quiet">
                Copies for undo are kept first. They take {formatBytes(batch.snapshot_bytes)}.
              </p>
            )}
            {!batch.applied && notes.length > 0 && (
              <details className="mt-3">
                <summary className="cursor-pointer text-meta text-quiet">What to know about the new sessions</summary>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-body text-quiet">
                  {notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
        <p role="status" className="mt-3 text-meta text-quiet empty:hidden">
          {doing}
        </p>
        {error !== null && (
          <p role="alert" className="mt-2 text-danger">
            {error}
          </p>
        )}
      </Dialog>
    </>
  );
}
