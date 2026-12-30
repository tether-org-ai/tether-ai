import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { Account } from "../../lib/accounts";
import { systemStatusQuery } from "../../lib/auth";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { describeError } from "../../lib/problem";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Banner } from "../ui/banner";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";
import { useToast } from "../ui/use-toast";

/**
 * The guide to one shared history for several Claude Code profiles (SDD 10.4, FR-ACC-05): choose the profiles, read
 * what happens, see the plan, then apply it. Offered when there are two or more.
 */
export function ShareHistory({ accounts }: { accounts: Account[] }) {
  const profiles = accounts.filter((account) => account.agent === "claude" && account.kind === "config-dir");
  const queryClient = useQueryClient();
  const toast = useToast();
  const status = useQuery(systemStatusQuery);
  const [open, setOpen] = useState(false);
  const [left, setLeft] = useState<readonly string[]>([]);
  const [shared, setShared] = useState("");
  const [planning, setPlanning] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  if (profiles.length < 2) return null;

  const blocked =
    status.data?.read_only === true
      ? "The server was started read-only"
      : status.data?.writes_enabled === true
        ? undefined
        : "Changing agent files is switched off on this server";
  const chosen = profiles.map((profile) => profile.id).filter((id) => !left.includes(id));

  async function preview() {
    setPlanning(true);
    setError(null);
    try {
      const folder = shared.trim();
      setPlan(await buildPlan("history_share", { profiles: chosen, ...(folder === "" ? {} : { shared: folder }) }));
      setOpen(false);
    } catch (caught) {
      setError(caught);
      setOpen(true);
    } finally {
      setPlanning(false);
    }
  }

  function applied(operationId: string) {
    toast.show("The history is shared", "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show("Put back as it was");
            },
            (failed: unknown) => {
              toast.show(describeError(failed), "error");
            },
          );
      },
    });
    void queryClient.invalidateQueries();
  }

  return (
    <>
      <Button
        disabled={blocked !== undefined}
        title={blocked}
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        Share history
      </Button>
      {open ? (
        <Dialog
          open
          onOpenChange={(next) => {
            if (!next && !planning) setOpen(false);
          }}
          title="Share one history"
          description="Chosen Claude Code profiles keep their sessions in one folder, so each sees the sessions of all."
          footer={
            <>
              <Button
                variant="quiet"
                disabled={planning}
                onClick={() => {
                  setOpen(false);
                }}
              >
                Cancel
              </Button>
              <Button variant="primary" busy={planning} disabled={chosen.length < 2} onClick={() => void preview()}>
                Preview
              </Button>
            </>
          }
        >
          <div className="flex flex-col gap-4">
            <ul className="list-disc space-y-1 pl-5 text-body">
              <li>Close Claude Code in these profiles first.</li>
              <li>Each profile keeps its own sign-in, settings and skills.</li>
              <li>You see every file that moves before anything changes, and you can undo it from History.</li>
            </ul>
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-1 text-meta font-medium">Profiles that share the history</legend>
              {profiles.map((profile) => (
                <label key={profile.id} className="flex items-center gap-2 text-body">
                  <input
                    type="checkbox"
                    checked={!left.includes(profile.id)}
                    onChange={() => {
                      setLeft(
                        left.includes(profile.id) ? left.filter((id) => id !== profile.id) : [...left, profile.id],
                      );
                    }}
                  />
                  {profile.root}
                </label>
              ))}
            </fieldset>
            <Field
              label="Shared folder"
              hint="Leave empty to use ~/.claude-shared/projects."
              value={shared}
              onChange={(event) => {
                setShared(event.target.value);
              }}
            />
            {error === null ? null : (
              <Banner tone="danger">
                <span role="alert">{describeError(error)}</span>
              </Banner>
            )}
          </div>
        </Dialog>
      ) : null}
      <PlanPreviewDialog
        key={plan?.id}
        plan={plan}
        onClose={() => {
          setPlan(null);
        }}
        onRebuild={() => void preview()}
        onApplied={applied}
      />
    </>
  );
}
