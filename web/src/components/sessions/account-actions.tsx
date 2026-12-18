import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { accountTitle, accountsQuery } from "../../lib/accounts";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { describeError } from "../../lib/problem";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { useToast } from "../ui/use-toast";

type Kind = "account_move" | "account_copy";

/**
 * Put a Claude Desktop session in another account: move it (it leaves the first account's list) or copy it (two
 * independent sessions) (FR-ACC-04, FR-ACC-07). The plan is shown first, and Undo follows.
 */
export function AccountActions({
  sessionKey,
  listedIn,
  disabledReason,
}: {
  sessionKey: string;
  /** The Desktop accounts that list the session now. */
  listedIn: string[];
  /** Why the button is off, or undefined when it is on. */
  disabledReason: string | undefined;
}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const accounts = useQuery(accountsQuery);
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<Kind>("account_move");
  const [target, setTarget] = useState("");
  const [source, setSource] = useState("");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [last, setLast] = useState<Record<string, unknown> | null>(null);

  const desktop = (accounts.data ?? []).filter((account) => account.kind === "desktop-account");
  const from = source === "" ? listedIn[0] : source;
  const targets = desktop.filter((account) => !listedIn.includes(account.id) || kind === "account_copy");
  const choices = targets.filter((account) => account.id !== from);

  async function preview() {
    const params = { session: sessionKey, target, ...(listedIn.length > 1 ? { from } : {}) };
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
    toast.show(kind === "account_move" ? "Session moved" : "Session copied", "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show(kind === "account_move" ? "Session moved back" : "Copy removed");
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
        disabled={disabledReason !== undefined || listedIn.length === 0}
        title={
          disabledReason ??
          (listedIn.length === 0 ? "Only a session shown in Claude Desktop can be put in another account" : undefined)
        }
        onClick={() => {
          setError(null);
          setTarget("");
          setOpen(true);
        }}
      >
        Other account…
      </Button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title="Put this session in another account"
        description="Choose a Claude Desktop account. You will see what is written before it is."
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
              disabled={target === ""}
              onClick={() => {
                void preview();
              }}
            >
              Preview
            </Button>
          </>
        }
      >
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-meta font-medium">What to do</legend>
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="account-kind"
              checked={kind === "account_move"}
              onChange={() => {
                setKind("account_move");
                setTarget("");
              }}
            />
            <span>Move it. It leaves the account it is in.</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="account-kind"
              checked={kind === "account_copy"}
              onChange={() => {
                setKind("account_copy");
                setTarget("");
              }}
            />
            <span>Copy it. Both keep their own conversation from here on.</span>
          </label>
        </fieldset>
        {listedIn.length > 1 && (
          <label className="mt-3 flex flex-col gap-1 text-meta font-medium">
            From
            <select
              value={from}
              onChange={(event) => {
                setSource(event.target.value);
              }}
              className="rounded-button border border-control-edge bg-surface p-2 font-normal"
            >
              {listedIn.map((id) => {
                const account = desktop.find((candidate) => candidate.id === id);
                return (
                  <option key={id} value={id}>
                    {account === undefined ? id : accountTitle(account)}
                  </option>
                );
              })}
            </select>
          </label>
        )}
        <label className="mt-3 flex flex-col gap-1 text-meta font-medium">
          To
          <select
            value={target}
            onChange={(event) => {
              setTarget(event.target.value);
            }}
            className="rounded-button border border-control-edge bg-surface p-2 font-normal"
          >
            <option value="">Choose an account</option>
            {choices.map((account) => (
              <option key={account.id} value={account.id}>
                {accountTitle(account)}
              </option>
            ))}
          </select>
        </label>
        {choices.length === 0 && <p className="mt-2 text-quiet">There is no other Claude Desktop account.</p>}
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
