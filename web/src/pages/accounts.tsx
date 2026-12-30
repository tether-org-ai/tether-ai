import { useQuery } from "@tanstack/react-query";

import { AgentMark } from "../components/agent-mark";
import { ProfileRow } from "../components/accounts/profile-row";
import { ShareHistory } from "../components/accounts/share-history";
import { Page } from "../components/shell/page";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { accountsQuery, type Account } from "../lib/accounts";
import { describeError } from "../lib/problem";

interface Group {
  key: string;
  agent: string;
  heading: string;
  version: string | null;
  accounts: Account[];
}

/** What the profiles of an agent are called when the agent has more than one kind of them. */
const KIND_GROUP: Record<string, string> = { "config-dir": "CLI profiles", "desktop-account": "Desktop accounts" };

/** The profiles grouped by agent, and by kind where an agent has both; the groups in the order the API lists them. */
function groupAccounts(accounts: Account[]): Group[] {
  const kinds = new Map<string, Set<string>>();
  for (const account of accounts) kinds.set(account.agent, (kinds.get(account.agent) ?? new Set()).add(account.kind));
  const groups = new Map<string, Group>();
  for (const account of accounts) {
    const key = `${account.agent}:${account.kind}`;
    const group = groups.get(key);
    if (group !== undefined) {
      group.accounts.push(account);
      continue;
    }
    const several = (kinds.get(account.agent)?.size ?? 0) > 1;
    groups.set(key, {
      key,
      agent: account.agent,
      heading: several ? `${account.agent_name} · ${KIND_GROUP[account.kind] ?? account.kind}` : account.agent_name,
      version: account.agent_version,
      accounts: [account],
    });
  }
  return [...groups.values()];
}

/** `/accounts`: the profiles of every agent, by agent, each with a label the person can set (SDD 13.2). */
export function AccountsPage() {
  const accounts = useQuery(accountsQuery);
  const count = accounts.data?.length;
  return (
    <Page
      title="Accounts"
      width={1180}
      loose
      subtitle={
        count === undefined
          ? undefined
          : `${String(count)} ${count === 1 ? "profile" : "profiles"} on this computer. Each is named by its own account.`
      }
      actions={
        <>
          <ShareHistory accounts={accounts.data ?? []} />
          <Button releaseTwo>Add a profile folder</Button>
        </>
      }
    >
      {accounts.isPending && <Spinner label="Reading the accounts" />}
      {accounts.isError && (
        <div role="alert" className="flex flex-col items-start gap-2 text-danger">
          <p>{describeError(accounts.error)}</p>
          <Button
            onClick={() => {
              void accounts.refetch();
            }}
          >
            Try again
          </Button>
        </div>
      )}
      {accounts.isSuccess &&
        (accounts.data.length === 0 ? (
          <p className="text-quiet">No agent profiles were found on this machine.</p>
        ) : (
          groupAccounts(accounts.data).map((group) => (
            <section key={group.key} aria-labelledby={`group-${group.key}`} className="flex flex-col gap-[10px]">
              <h2 id={`group-${group.key}`} className="flex items-center gap-[10px] text-[16px] font-semibold">
                <AgentMark agent={group.agent} className="size-5" />
                {group.heading}
                {group.version !== null && (
                  <span className="text-[13px] font-normal text-quiet">version {group.version}</span>
                )}
              </h2>
              <ul className="m-0 list-none rounded-panel border border-line bg-surface p-0">
                {group.accounts.map((account) => (
                  <ProfileRow key={account.id} account={account} />
                ))}
              </ul>
            </section>
          ))
        ))}
    </Page>
  );
}
