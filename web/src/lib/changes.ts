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

/** How far a job is, from 0 to 1, and what it is doing. */
export type Report = (progress: number, message: string) => void;

/** Wait for a job and answer with its result. A failure comes back as the `ApiError` its code describes. */
export async function waitForJob(jobId: string, report?: Report, intervalMs = 250): Promise<unknown> {
  for (;;) {
    const job = unwrap(await api.GET("/api/jobs/{job_id}", { params: { path: { job_id: jobId } } }));
    if (job.status === "failed")
      throw new ApiError({
        status: 500,
        code: job.error_code ?? "INTERNAL_ERROR",
        message: job.error ?? "The change failed.",
      });
    if (job.status === "done") return job.result;
    report?.(job.progress, job.message);
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}

/** Wait for a write job (VERIFY_FAILED, ... when it fails). */
export async function finishJob(jobId: string, intervalMs = 250): Promise<{ operationId: string }> {
  const result = (await waitForJob(jobId, undefined, intervalMs)) as { operation_id?: string } | null;
  return { operationId: result?.operation_id ?? "" };
}

/** Undo a change that was just made, and wait for it: the toast's "Undo", the only one in the app. */
export async function undoNow(operationId: string): Promise<void> {
  const { job_id } = unwrap(
    await api.POST("/api/operations/{operation_id}/undo", {
      params: { path: { operation_id: operationId } },
      body: { force: false },
    }),
  );
  await finishJob(job_id);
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
