import { api } from "../api/client";
import type { components } from "../api/schema";
import { waitForJob, type Report } from "./changes";
import { unwrap } from "./problem";

export type Batch = components["schemas"]["BatchOut"];
export type BatchItem = components["schemas"]["BatchItemOut"];

/** The most sessions one request takes: a page of the list. */
export const MOST_AT_ONCE = 100;

export const readBatch = async (id: string): Promise<Batch> =>
  unwrap(await api.GET("/api/batches/{batch_id}", { params: { path: { batch_id: id } } }));

/** Plan the same for each session and answer with what the plans say. Nothing is written. */
export async function prepareBatch(
  kind: "transfer" | "handoff",
  sessions: readonly string[],
  target: string,
  report?: Report,
): Promise<Batch> {
  const { job_id } = unwrap(
    await api.POST("/api/batches/{kind}", { params: { path: { kind } }, body: { sessions, target } }),
  );
  const result = (await waitForJob(job_id, report)) as { batch_id: string };
  return readBatch(result.batch_id);
}

/** Write the plans one after the other, and answer with how each session went. */
export async function applyBatch(id: string, report?: Report): Promise<Batch> {
  const { job_id } = unwrap(await api.POST("/api/batches/{batch_id}/apply", { params: { path: { batch_id: id } } }));
  await waitForJob(job_id, report);
  return readBatch(id);
}

export interface BatchUndone {
  undone: number;
  failed: { title: string; problem: string }[];
}

/** Take back everything the batch made. */
export async function undoBatch(id: string): Promise<BatchUndone> {
  const { job_id } = unwrap(await api.POST("/api/batches/{batch_id}/undo", { params: { path: { batch_id: id } } }));
  return (await waitForJob(job_id)) as BatchUndone;
}
