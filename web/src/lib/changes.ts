import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { ApiError, unwrap } from "./problem";

export type Operation = components["schemas"]["OperationOut"];
export type Plan = components["schemas"]["PlanOut"];

/** The history, newest first. Its key starts with `operations`; apply and undo refresh it. */
export const operationsQuery = queryOptions({
  queryKey: ["operations", "list"],
  queryFn: async ({ signal }) =>
    unwrap(await api.GET("/api/operations", { params: { query: { limit: 100 } }, signal })).operations,
});

/** Ask the server to plan a change of this kind. Nothing is written; the plan lives for ten minutes. */
export async function buildPlan(kind: string, params: Record<string, unknown>): Promise<Plan> {
  return unwrap(await api.POST("/api/plans/{kind}", { params: { path: { kind } }, body: params }));
}

/** Start writing a plan. Answers with the job that does it. */
export async function startApply(planId: string): Promise<string> {
  return unwrap(await api.POST("/api/plans/{plan_id}/apply", { params: { path: { plan_id: planId } } })).job_id;
}

/** Start undoing a change; `force` goes ahead although files changed since. Answers with the job. */
export async function startUndo(operationId: string, force: boolean): Promise<string> {
  return unwrap(
    await api.POST("/api/operations/{operation_id}/undo", {
      params: { path: { operation_id: operationId } },
      body: { force },
    }),
  ).job_id;
}

/** Wait for a write job. A failure comes back as the `ApiError` its code describes (VERIFY_FAILED, ...). */
export async function finishJob(jobId: string, intervalMs = 250): Promise<{ operationId: string }> {
  for (;;) {
    const job = unwrap(await api.GET("/api/jobs/{job_id}", { params: { path: { job_id: jobId } } }));
    if (job.status === "failed")
      throw new ApiError({
        status: 500,
        code: job.error_code ?? "INTERNAL_ERROR",
        message: job.error ?? "The change failed.",
      });
    if (job.status === "done") {
      const result = job.result as { operation_id?: string } | null;
      return { operationId: result?.operation_id ?? "" };
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}

/** Undo a change and wait for it, for a button that has no dialog of its own (the toast's "Undo"). */
export async function undoNow(operationId: string): Promise<void> {
  await finishJob(await startUndo(operationId, false));
}

/** How a change ended, in words. */
export function statusText(status: string): string {
  switch (status) {
    case "applied":
      return "Done";
    case "undone":
      return "Undone";
    case "rolled_back":
      return "Failed, put back";
    case "failed":
      return "Failed, needs a look";
    case "applying":
      return "Running";
    default:
      return status;
  }
}

/** The reasons a plan or undo is refused that a new plan can fix (a file moved on, the plan went stale). */
export const REBUILDABLE = new Set(["HASH_CONFLICT", "PLAN_EXPIRED", "LIVE_TARGET"]);
