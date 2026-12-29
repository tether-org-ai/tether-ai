import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { MOST_AT_ONCE } from "../../lib/batches";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { fetchZip } from "../../lib/export";
import { describeError } from "../../lib/problem";
import type { SessionSummary } from "../../lib/sessions";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Button } from "../ui/button";
import { useToast } from "../ui/use-toast";
import { FormatMenu } from "./export-menu";
import { SendManyButton } from "./send-many-dialog";

const count = (n: number) => (n === 1 ? "1 session" : `${String(n)} sessions`);

/** What can be done with the sessions that are ticked (FR-SES-16). It sits above the list while they are picked. */
export function SelectionBar({
  chosen,
  onClear,
  disabledReason,
}: {
  chosen: readonly SessionSummary[];
  onClear: () => void;
  /** Why nothing can be changed here, or undefined when it can. Exporting always works. */
  disabledReason: string | undefined;
}) {
  const keys = chosen.map((session) => session.key);
  return (
    <div
      role="region"
      aria-label="Selected sessions"
      className="flex flex-wrap items-center gap-2 rounded-panel border border-line bg-surface px-4 py-3"
    >
      <p role="status" className="mr-auto text-body font-medium">
        {chosen.length === 0 ? "Tick the sessions you want." : `${count(chosen.length)} selected`}
        {chosen.length >= MOST_AT_ONCE && (
          <span className="font-normal text-quiet"> · {MOST_AT_ONCE} is the most at once</span>
        )}
      </p>
      {chosen.length > 0 && (
        <>
          <Button variant="quiet" size="sm" onClick={onClear}>
            Clear
          </Button>
          <FormatMenu size="sm" fetchFile={(format) => fetchZip(keys, format)} />
          <SendManyButton chosen={chosen} disabledReason={disabledReason} />
          <DeleteManyButton keys={keys} disabledReason={disabledReason} />
        </>
      )}
    </div>
  );
}

/** Move them to the trash as one change: one preview and one undo for all. */
function DeleteManyButton({ keys, disabledReason }: { keys: readonly string[]; disabledReason: string | undefined }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);

  async function preview() {
    setBusy(true);
    try {
      setPlan(await buildPlan("delete", { sessions: keys }));
    } catch (problem) {
      toast.show(describeError(problem), "error");
    } finally {
      setBusy(false);
    }
  }

  async function undo(operationId: string) {
    try {
      await undoNow(operationId);
      await queryClient.invalidateQueries();
      toast.show("The sessions are back");
    } catch (problem) {
      toast.show(describeError(problem), "error");
    }
  }

  return (
    <>
      <Button
        size="sm"
        variant="danger"
        busy={busy}
        disabled={disabledReason !== undefined}
        title={disabledReason}
        onClick={() => void preview()}
      >
        Delete
      </Button>
      <PlanPreviewDialog
        plan={plan}
        onClose={() => {
          setPlan(null);
        }}
        onRebuild={() => void preview()}
        onApplied={(operationId) => {
          toast.show("Moved to the trash", "info", { label: "Undo", onClick: () => void undo(operationId) });
          void queryClient.invalidateQueries();
        }}
      />
    </>
  );
}
