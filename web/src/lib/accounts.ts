import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { unwrap } from "./problem";

export type Account = components["schemas"]["AccountOut"];

/** Every profile of every agent. The key starts with `accounts`, so index events refresh it. */
export const accountsQuery = queryOptions({
  queryKey: ["accounts", "list"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/accounts", { signal })).accounts,
});

/** Name a profile, or with null remove its name. The server keeps it in `config.toml`. */
export async function setLabel(profileId: string, label: string | null): Promise<Account> {
  return unwrap(
    await api.PATCH("/api/accounts/{profile_id}", { params: { path: { profile_id: profileId } }, body: { label } }),
  );
}

/** What a profile is called on screen: the person's own name for it, else who it belongs to, else where it is. */
export function accountTitle(account: Account): string {
  return account.label ?? account.display_name ?? account.email ?? account.root;
}

/** The kinds of profile the API names, in words. A kind this list does not know is shown as it is. */
export function kindText(kind: string): string {
  if (kind === "config-dir") return "Config folder";
  if (kind === "desktop-account") return "Desktop account";
  return kind;
}
