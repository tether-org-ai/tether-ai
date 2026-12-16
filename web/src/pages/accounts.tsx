import { useQuery } from "@tanstack/react-query";

import { AccountCard } from "../components/accounts/account-card";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { accountsQuery } from "../lib/accounts";
import { describeError } from "../lib/problem";

/** `/accounts`: one card per profile of every agent, each with a label the person can set (SDD 13.2). */
export function AccountsPage() {
  const accounts = useQuery(accountsQuery);
  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Accounts</h1>
      <p className="text-sm text-muted">
        Each profile is one login or config folder of an agent. A label is a name of your own for it. Tether.ai never
        reads the files that hold the logins.
      </p>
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
          <p className="text-muted">No agent profiles were found on this machine.</p>
        ) : (
          <ul className="flex flex-col gap-3">
            {accounts.data.map((account) => (
              <AccountCard key={account.id} account={account} />
            ))}
          </ul>
        ))}
    </div>
  );
}
