import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import { unwrap } from "./problem";

/** The brief the server makes of a session. Nothing is written. */
export const briefQuery = (key: string) =>
  queryOptions({
    queryKey: ["handoff", key],
    queryFn: async ({ signal }) =>
      unwrap(await api.POST("/api/sessions/{key}/handoff", { params: { path: { key } }, signal })).text,
    gcTime: 0, // the session may go on before the dialog is opened again
  });
