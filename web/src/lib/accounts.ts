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
  return account.label ?? account.display_name ?? account.email ?? unnamedAccount(account) ?? account.root;
}

/**
 * Who a profile belongs to, on one line for its row: the name, the e-mail and the organization, as many as the agent
 * records. With none of them, say so, and show the first 8 characters of the account id when there is one, so two
 * accounts can still be told apart.
 */
export function accountDetails(account: Account): string {
  const parts = [account.display_name, account.email, account.org_name].filter((part): part is string => !!part);
  if (parts.length > 0) return parts.join(" · ");
  return account.account_uuid
    ? `No account name on file · ${account.account_uuid.slice(0, 8)}`
    : "No account name on file";
}

/**
 * The name of an account that nothing names (no label, display name or e-mail on file, but an account uuid): the
 * same "Desktop account" (for a folder of another kind, "Account") and the uuid's first 8 characters the server gives
 * it in the sessions list and its filter.
 */
function unnamedAccount(account: Account): string | undefined {
  const kind = account.kind === "desktop-account" ? "Desktop account" : "Account";
  return account.account_uuid ? `${kind} ${account.account_uuid.slice(0, 8)}` : undefined;
}

/** The kinds of profile the API names, in words. A kind this list does not know is shown as it is. */
export function kindText(kind: string): string {
  if (kind === "config-dir") return "Config folder";
  if (kind === "desktop-account") return "Desktop account";
  return kind;
}
