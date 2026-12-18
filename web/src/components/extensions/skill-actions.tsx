import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { systemStatusQuery } from "../../lib/auth";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { type Column, type Matrix } from "../../lib/extensions";
import { describeError } from "../../lib/problem";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { useToast } from "../ui/use-toast";

type Kind = "skill_copy" | "skill_delete";
interface Request {
  kind: Kind;
  params: Record<string, unknown>;
}

const DONE: Readonly<Record<Kind, string>> = { skill_copy: "Skill copied", skill_delete: "Skill removed" };

/**
 * Copy (a real copy or a link) and remove for the skill that is open (FR-SKL-04 to 06). Both show the plan first, with
 * the front-matter fields the other agent ignores named, and offer Undo afterwards.
 */
export function SkillActions({
  skillKey,
  name,
  profileId,
  matrix,
}: {
  skillKey: string;
  name: string;
  profileId: string;
  matrix: Matrix;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const status = useQuery(systemStatusQuery);
  const canWrite = status.data?.writes_enabled === true;
  const [plan, setPlan] = useState<Plan | null>(null);
  const [kind, setKind] = useState<Kind>("skill_copy");
  const [last, setLast] = useState<Request | null>(null);
  const [busy, setBusy] = useState(false);
  const [copying, setCopying] = useState<string[] | null>(null);
  const [link, setLink] = useState(false);
  const [overwrite, setOverwrite] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  async function make(request: Request) {
    setBusy(true);
    setFormError(null);
    try {
      setKind(request.kind);
      setLast(request);
      setPlan(await buildPlan(request.kind, request.params));
      setCopying(null);
    } catch (error) {
      if (request.kind === "skill_copy") setFormError(describeError(error));
      else toast.show(describeError(error), "error");
    } finally {
      setBusy(false);
    }
  }

  function applied(operationId: string) {
    toast.show(DONE[kind], "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show("Skill put back");
            },
            (error: unknown) => {
              toast.show(describeError(error), "error");
            },
          );
      },
    });
    void queryClient.invalidateQueries();
  }

  const targets: Column[] = matrix.columns.filter((column) => !column.profile_ids.includes(profileId));
  const reason = canWrite ? undefined : "Changing skills is not switched on yet";
  return (
    <>
      <div className="flex gap-2">
        <Button
          className="flex-1"
          disabled={!canWrite || targets.length === 0}
          title={reason}
          onClick={() => {
            setFormError(null);
            setCopying([]);
          }}
        >
          Copy to…
        </Button>
        <Button
          variant="danger"
          className="flex-1"
          disabled={!canWrite}
          title={reason}
          onClick={() => void make({ kind: "skill_delete", params: { keys: [skillKey] } })}
        >
          Remove
        </Button>
      </div>

      <Dialog
        open={copying !== null}
        onOpenChange={(open) => {
          if (!open) setCopying(null);
        }}
        title={`Copy ${name}`}
        description="Choose where to copy it. The preview names anything the other agent does not read."
        footer={
          <>
            <Button
              variant="quiet"
              onClick={() => {
                setCopying(null);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              busy={busy}
              disabled={(copying ?? []).length === 0}
              onClick={() => {
                const chosen = targets.filter((column) => (copying ?? []).includes(column.id));
                void make({
                  kind: "skill_copy",
                  params: {
                    keys: [skillKey],
                    mode: link ? "symlink" : "copy",
                    overwrite,
                    targets: chosen.map((column) => ({
                      profile_id: column.profile_ids[0],
                      scope: column.scope,
                      project: column.project,
                    })),
                  },
                });
              }}
            >
              Preview
            </Button>
          </>
        }
      >
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">Copy to</legend>
          {targets.map((column) => (
            <label key={column.id} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={(copying ?? []).includes(column.id)}
                onChange={(event) => {
                  setCopying((current) =>
                    event.target.checked
                      ? [...(current ?? []), column.id]
                      : (current ?? []).filter((id) => id !== column.id),
                  );
                }}
              />
              <span>{column.label}</span>
            </label>
          ))}
        </fieldset>
        <div className="mt-3 flex flex-col gap-2 border-t border-line pt-3">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={link}
              onChange={(event) => {
                setLink(event.target.checked);
              }}
            />
            <span>Link to the original instead of copying it</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={overwrite}
              onChange={(event) => {
                setOverwrite(event.target.checked);
              }}
            />
            <span>Replace a skill that is already there</span>
          </label>
        </div>
        {formError !== null && (
          <p role="alert" className="mt-2 text-danger">
            {formError}
          </p>
        )}
      </Dialog>

      <PlanPreviewDialog
        plan={plan}
        onClose={() => {
          setPlan(null);
        }}
        onRebuild={() => {
          if (last !== null) void make(last);
        }}
        onApplied={applied}
      />
    </>
  );
}
