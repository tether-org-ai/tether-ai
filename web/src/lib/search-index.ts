import { api } from "../api/client";
import { unwrapEmpty } from "./problem";

/** Empty the search index and have every session read again. The answer comes at once; the reading goes on after it. */
export async function rebuildIndex(): Promise<void> {
  unwrapEmpty(await api.POST("/api/system/index/rebuild"));
}
