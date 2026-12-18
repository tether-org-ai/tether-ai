import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { finishJob, REBUILDABLE, startApply, type Plan } from "../../lib/changes";
import { ApiError, describeError } from "../../lib/problem";
import { WarningIcon } from "../shell/icons";
import { Banner } from "../ui/banner";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";

/** More files than this, with some deleted, and the person must type a word before the change goes ahead. */
const TYPED_CONFIRMATION_FILES = 10;
const CONFIRM_WORD = "apply";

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
 * The preview every change goes through (SDD 13.4): what will happen to each file, the warnings, then Apply. A refusal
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
      description="Nothing has been changed yet. Check what will happen, then apply it."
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
      {plan.warnings.length > 0 ? (
        <div className="mt-3 flex flex-col gap-2">
          {plan.warnings.map((warning) => (
            <Banner key={warning} tone="caution" icon={<WarningIcon />}>
              {warning}
            </Banner>
          ))}
        </div>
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
