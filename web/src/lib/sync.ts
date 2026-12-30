import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap, unwrapEmpty } from "./problem";

export type SyncKind = "skills" | "mcp";
export type SyncList = components["schemas"]["SyncOut"];
export type Group = components["schemas"]["GroupOut"];
export type Place = components["schemas"]["PlaceOut"];
export type GroupBody = components["schemas"]["GroupIn"];
export type SyncState = components["schemas"]["SyncCellOut"]["state"];

/** The groups of one kind with their drift. The key starts with `skills` or `mcp`, so index events refresh it. */
export const syncQuery = (kind: SyncKind) =>
  queryOptions({
    queryKey: [kind, "sync"],
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/sync", { params: { query: { kind } }, signal })),
  });

export async function saveGroup(kind: SyncKind, name: string, body: GroupBody): Promise<Group> {
  return unwrap(await api.PUT("/api/sync/{kind}/{name}", { params: { path: { kind, name } }, body }));
}

/** Forget a group. No agent file changes. */
export async function removeGroup(kind: SyncKind, name: string): Promise<void> {
  unwrapEmpty(await api.DELETE("/api/sync/{kind}/{name}", { params: { path: { kind, name } } }));
}

/** What each cell of a group says. */
export const SYNC_WORDS: Record<SyncState, string> = {
  source: "Source",
  same: "Same",
  differs: "Differs",
  missing: "Missing",
  impossible: "Not possible",
};
