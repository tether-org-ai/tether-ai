import { api } from "./client";
import type { components } from "./schema";

export type Health = components["schemas"]["Health"];

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const { data, response } = await api.GET("/api/health", { signal });
  if (data === undefined) throw new Error(`API answered ${String(response.status)}`);
  return data;
}
