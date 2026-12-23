import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { systemStatusQuery } from "../../lib/auth";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { serverJson, type Column, type McpDetail, type Matrix } from "../../lib/extensions";
import { describeError } from "../../lib/problem";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { useToast } from "../ui/use-toast";

type Kind = "mcp_edit" | "mcp_copy" | "mcp_delete" | "mcp_enable";

const DONE: Readonly<Record<Kind, [string, string]>> = {
  mcp_edit: ["Server changed", "Server restored"],
  mcp_copy: ["Server copied", "Copy removed"],
  mcp_delete: ["Server deleted", "Server restored"],
  mcp_enable: ["Server switched", "Server switched back"],
};

/**
 * Edit, copy, switch off and delete for the server that is open (FR-MCP-04 to 08). Every one shows the plan first, with
 * the secrets masked, and offers Undo afterwards. They stay off until changes are switched on.
 */
export function McpActions({ serverKey, server, matrix }: { serverKey: string; server: McpDetail; matrix: Matrix }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const status = useQuery(systemStatusQuery);
  const canWrite = status.data?.writes_enabled === true;
  const [plan, setPlan] = useState<Plan | null>(null);
  const [kind, setKind] = useState<Kind>("mcp_edit");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const [copying, setCopying] = useState<string[] | null>(null);
  const [last, setLast] = useState<{ kind: Kind; params: Record<string, unknown> } | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  async function make(next: Kind, params: Record<string, unknown>) {
    setBusy(true);
    setFormError(null);
    try {
      setKind(next);
      setLast({ kind: next, params });
      setPlan(await buildPlan(next, params));
      setEditing(null);
      setCopying(null);
    } catch (error) {
      if (next === "mcp_edit" || next === "mcp_copy") setFormError(describeError(error));
      else toast.show(describeError(error), "error");
    } finally {
      setBusy(false);
    }
  }

  function applied(operationId: string) {
    const [done, back] = DONE[kind];
    toast.show(done, "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show(back);
            },
            (error: unknown) => {
              toast.show(describeError(error), "error");
            },
          );
      },
    });
    void queryClient.invalidateQueries();
  }

  // A plugin's server is the plugin's to change, so it is view-only; its copy can go to the agent's own servers too.
  const fromPlugin = server.plugin !== null;
  const targets: Column[] = matrix.columns.filter(
    (column) => column.scope !== "plugin" && (fromPlugin || !column.profile_ids.includes(server.profile_id)),
  );
  const reason = canWrite ? undefined : "Changing servers is not switched on yet";
  return (
    <>
      {fromPlugin && (
        <p className="text-[13px] text-quiet">
          View only: it comes from the {server.plugin} plugin, and an update of the plugin would undo a change made
          here.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {!fromPlugin && (
          <Button
            disabled={!canWrite}
            title={reason}
            onClick={() => {
              setFormError(null);
              setEditing(serverJson(server));
            }}
          >
            Edit
          </Button>
        )}
        <Button
          disabled={!canWrite || targets.length === 0}
          title={reason}
          onClick={() => {
            setFormError(null);
            setCopying([]);
          }}
        >
          Copy to…
        </Button>
        {!fromPlugin && (
          <>
            <Button
              disabled={!canWrite}
              title={reason}
              onClick={() => void make("mcp_enable", { keys: [serverKey], enabled: !server.enabled })}
            >
              {server.enabled ? "Switch off" : "Switch on"}
            </Button>
            <Button
              variant="danger"
              disabled={!canWrite}
              title={reason}
              onClick={() => void make("mcp_delete", { keys: [serverKey] })}
            >
              Delete
            </Button>
          </>
        )}
      </div>

      <Dialog
        open={editing !== null}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
        title={`Edit ${server.name}`}
        description="Change the settings as JSON. A secret that still shows its dots stays as it is."
        className="w-[min(40rem,94vw)]"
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
              busy={busy}
              onClick={() => {
                try {
                  const parsed: unknown = JSON.parse(editing ?? "{}");
                  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) throw new Error();
                  void make("mcp_edit", { key: serverKey, server: parsed });
                } catch {
                  setFormError("This is not a JSON object.");
                }
              }}
            >
              Preview
            </Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 text-meta font-medium">
          Settings
          <textarea
            value={editing ?? ""}
            rows={12}
            spellCheck={false}
            onChange={(event) => {
              setEditing(event.target.value);
            }}
            className="rounded-button border border-control-edge bg-surface p-3 font-mono text-code font-normal"
          />
        </label>
        {formError !== null && (
          <p role="alert" className="mt-2 text-danger">
            {formError}
          </p>
        )}
      </Dialog>

      <Dialog
        open={copying !== null}
        onOpenChange={(open) => {
          if (!open) setCopying(null);
        }}
        title={`Copy ${server.name}`}
        description="Choose where to copy it. A server the other agent cannot run is left out, and the preview says so."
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
                void make("mcp_copy", {
                  keys: [serverKey],
                  targets: chosen.map((column) => ({
                    profile_id: column.profile_ids[0],
                    scope: column.scope,
                    project: column.project,
                  })),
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
          if (last !== null) void make(last.kind, last.params);
        }}
        onApplied={applied}
      />
    </>
  );
}
