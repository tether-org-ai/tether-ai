import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";

import { finishJob, REBUILDABLE, startApply, type Plan } from "../../lib/changes";
import { formatBytes } from "../../lib/format";
import { ApiError, describeError } from "../../lib/problem";
import { Banner } from "../ui/banner";
import { Button } from "../ui/button";
import { CopyButton } from "../ui/copy-button";
import { Dialog } from "../ui/dialog";

/** More files than this, with some deleted, and the person must type a word before the change goes ahead. */
const TYPED_CONFIRMATION_FILES = 10;
const CONFIRM_WORD = "apply";
/** The plain points shown at once; the rest wait behind "Show more". Cautions are never folded. */
const POINTS_SHOWN = 3;

function DiffLines({ diff }: { diff: string }) {
  return (
    <pre className="mt-2 max-h-56 overflow-auto rounded-button border border-line bg-hover p-3 font-mono text-meta">
      {diff.split("\n").map((line, index) => (
        <span
          key={index}
          className={line.startsWith("+") ? "text-success-fg" : line.startsWith("-") ? "text-danger-fg" : undefined}
        >
          {line + "\n"}
        </span>
      ))}
    </pre>
  );
}

/**
 * What the change has to say, as one calm list. The cautions (an agent that may be using the files, a change that is
 * blocked) come first with a lead-in, because they are worth a look before Apply; the rest is plain information.
 */
function PointsToConsider({ cautions, notes }: { cautions: readonly string[]; notes: readonly string[] }) {
  const headingId = useId();
  if (cautions.length === 0 && notes.length === 0) return null;
  const folded = notes.slice(POINTS_SHOWN);
  return (
    <section aria-labelledby={headingId} className="mt-4 rounded-button border border-line bg-hover px-4 py-3">
      <h3 id={headingId} className="text-body font-medium">
        Points to consider
      </h3>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-body text-quiet">
        {cautions.map((caution) => (
          <li key={caution}>
            <strong className="font-medium text-caution-fg">Check first: </strong>
            {caution}
          </li>
        ))}
        {notes.slice(0, POINTS_SHOWN).map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
      {folded.length > 0 ? (
        <details className="mt-1">
          <summary className="cursor-pointer text-meta text-quiet">
            Show {folded.length} more {folded.length === 1 ? "point" : "points"}
          </summary>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-body text-quiet">
            {folded.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

export interface PlanPreviewDialogProps {
  /** The plan to show, or null for no dialog. */
  plan: Plan | null;
  onClose: () => void;
  /** Make a new plan, after one that went stale or whose files moved on. Offered with the refusal that needs it. */
  onRebuild?: () => void;
  /** The change was written; `operationId` is what the history calls it, so the caller can offer "Undo". */
  onApplied?: (operationId: string) => void;
}

/**
 * The preview every change goes through (SDD 13.4): what will happen to each file, the points to consider, then Apply. A refusal
 * (the agent is running, a file changed, the plan is too old) is explained here, with "Build the plan again" where a
 * new plan would help.
 */
export function PlanPreviewDialog({ plan, onClose, onRebuild, onApplied }: PlanPreviewDialogProps) {
  const queryClient = useQueryClient();
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [typed, setTyped] = useState("");
  if (plan === null) return null;

  const deletes = plan.preview.filter((item) => item.change === "delete").length;
  const needsTyping = plan.preview.length > TYPED_CONFIRMATION_FILES && deletes > 0;
  const confirmed = !needsTyping || typed.trim().toLowerCase() === CONFIRM_WORD;
  const refusal = error instanceof ApiError ? error : null;
  // A refusal says again why the change is blocked, in the red banner below: show the reason once.
  const cautions = refusal === null ? plan.cautions : plan.cautions.filter((c) => !c.startsWith(refusal.message));

  async function apply(current: Plan) {
    setApplying(true);
    setError(null);
    try {
      const { operationId } = await finishJob(await startApply(current.id));
      await queryClient.invalidateQueries({ queryKey: ["operations"] });
      onApplied?.(operationId);
      onClose();
    } catch (caught) {
      setError(caught);
    } finally {
      setApplying(false);
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !applying) onClose();
      }}
      title={plan.title}
      description="Nothing has been changed yet. Check what will happen, then apply it. You can undo it for 5 seconds after that."
      className="w-[min(44rem,94vw)]"
      footer={
        <>
          <Button variant="quiet" onClick={onClose} disabled={applying}>
            Cancel
          </Button>
          {refusal !== null && REBUILDABLE.has(refusal.code) && onRebuild !== undefined ? (
            <Button variant="secondary" onClick={onRebuild}>
              Build the plan again
            </Button>
          ) : null}
          <Button
            variant="primary"
            busy={applying}
            disabled={!confirmed || (refusal !== null && REBUILDABLE.has(refusal.code))}
            onClick={() => void apply(plan)}
          >
            Apply
          </Button>
        </>
      }
    >
      <ul aria-label="Files" className="flex max-h-[45vh] flex-col gap-3 overflow-auto">
        {plan.preview.map((item) => (
          <li key={item.path} className="rounded-button border border-line px-3 py-2">
            <div className="flex flex-wrap items-baseline gap-2">
              <span className="text-label font-medium text-quiet uppercase">{item.change}</span>
              <code className="font-mono text-meta break-all">{item.path}</code>
            </div>
            <p className="text-body text-quiet">{item.summary}</p>
            {item.diff ? (
              <details>
                <summary className="cursor-pointer text-meta text-quiet">Show the difference</summary>
                <DiffLines diff={item.diff} />
              </details>
            ) : null}
          </li>
        ))}
      </ul>
      {plan.snapshot_bytes > 0 ? (
        <p className="mt-3 text-meta text-quiet">
          A copy for undo is kept first. It takes {formatBytes(plan.snapshot_bytes)}.
        </p>
      ) : null}
      <PointsToConsider cautions={cautions} notes={plan.warnings} />
      {plan.next_command ? (
        <section aria-label="Go on from here" className="mt-4">
          <h3 className="mb-1 text-body font-medium">After you apply, go on with</h3>
          <div className="flex items-center gap-2 rounded-button bg-night py-2 pr-2 pl-3 text-rail-bright">
            <code className="min-w-0 flex-1 font-mono text-code break-all select-all">{plan.next_command}</code>
            <CopyButton compact text={plan.next_command} label="Copy the command" />
          </div>
        </section>
      ) : null}
      {needsTyping ? (
        <label className="mt-3 block text-body">
          This deletes files. Type <b>{CONFIRM_WORD}</b> to go ahead.
          <input
            className="mt-1 block h-10 w-full rounded-button border border-control-edge bg-surface px-3"
            value={typed}
            onChange={(event) => {
              setTyped(event.target.value);
            }}
          />
        </label>
      ) : null}
      {error === null ? null : (
        <Banner tone="danger" className="mt-3">
          <span role="alert">{describeError(error)}</span>
          {refusal !== null && refusal.files.length > 0 ? (
            <ul className="mt-1 list-disc pl-5 font-mono text-meta">
              {refusal.files.map((file) => (
                <li key={file}>{file}</li>
              ))}
            </ul>
          ) : null}
        </Banner>
      )}
    </Dialog>
  );
}
