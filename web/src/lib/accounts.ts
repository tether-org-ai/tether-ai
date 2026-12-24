import { queryOptions } from "@tanstack/react-query";

import { api } from "../api/client";
import type { components } from "../api/schema";
import { agentName } from "./agents";
import { unwrap } from "./problem";

export type Account = components["schemas"]["AccountOut"];

/** Every profile of every agent. The key starts with `accounts`, so index events refresh it. */
export const accountsQuery = queryOptions({
  queryKey: ["accounts", "list"],
  queryFn: async ({ signal }) => unwrap(await api.GET("/api/accounts", { signal })).accounts,
});

/** What a profile is called on screen: its account's own name, or `Account1`, `Account2`... when it has none. */
export function accountTitle(account: Account): string {
  return account.title;
}

/** Under the title: the account's e-mail and organization, as many as the agent records. */
export function accountDetails(account: Account): string {
  const parts = [account.email, account.org_name].filter((part): part is string => !!part);
  return parts.length > 0 ? parts.join(" · ") : "No e-mail or organization on file";
}

/** The kinds of profile the API names, in words. A kind this list does not know is shown as it is. */
export function kindText(kind: string): string {
  if (kind === "config-dir") return "Config folder";
  if (kind === "desktop-account") return "Desktop account";
  return kind;
}

/** An account in a list of places a session can go: the agent and where it lives there (Claude Code or Claude Desktop),
 * the account and its e-mail. */
export function destinationText(account: Account): string {
  const where = account.kind === "desktop-account" ? " Desktop" : account.agent === "claude" ? " Code" : "";
  const who = account.email ? `${accountTitle(account)} · ${account.email}` : accountTitle(account);
  return `${agentName(account.agent)}${where}: ${who}`;
}

/** Where to look for the session afterwards, when Claude Code and Claude Desktop can be mixed up; else null. */
export function destinationHint(account: Account | undefined, choices: Account[]): string | null {
  if (account === undefined) return null;
  if (account.kind === "desktop-account")
    return "It shows in this account's sidebar. Restart Claude Desktop to see it.";
  const desktopToo = choices.some((other) => other.kind === "desktop-account" && other.agent === account.agent);
  return desktopToo ? "It will not show in Claude Desktop. For that, pick a Claude Desktop account." : null;
}
