import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap } from "./problem";

export type ModelOffer = components["schemas"]["ModelOffer"];
export type ModelCheck = components["schemas"]["ModelCheck"];

/** The brief the server makes of a session, and the model that could write it instead. Nothing is written or sent. */
export const briefQuery = (key: string) =>
  queryOptions({
    queryKey: ["handoff", key],
    queryFn: async ({ signal }) =>
      unwrap(await api.POST("/api/sessions/{key}/handoff", { params: { path: { key } }, signal })),
    gcTime: 0, // the session may go on before the dialog is opened again
  });

/** What would be sent to the model, and where. Nothing is sent. */
export async function checkModel(key: string, hide: string[]): Promise<ModelCheck> {
  const answer = await api.POST("/api/sessions/{key}/handoff/model/check", {
    params: { path: { key } },
    body: { hide_texts: hide },
  });
  return unwrap(answer);
}

/** Send exactly what `confirm` stands for to the model, and get back the brief it writes. */
export async function askModel(key: string, hide: string[], confirm: string, signal: AbortSignal) {
  const answer = await api.POST("/api/sessions/{key}/handoff/model", {
    params: { path: { key } },
    body: { hide_texts: hide, confirm },
    signal,
  });
  return unwrap(answer);
}
