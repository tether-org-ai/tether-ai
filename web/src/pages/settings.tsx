import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { AgentMark } from "../components/agent-mark";
import { PasswordForm, UsernameForm } from "../components/settings/change-forms";
import { SignIns } from "../components/settings/sign-ins";
import { Spinner } from "../components/ui/spinner";
import { Table, Td, Th } from "../components/ui/table";
import { Tabs } from "../components/ui/tabs";
import { accountTitle, accountsQuery, kindText } from "../lib/accounts";
import { adminAccountQuery } from "../lib/admin";
import { formatCount, formatMoment } from "../lib/format";
import { describeError } from "../lib/problem";

function AccountTab() {
  const account = useQuery(adminAccountQuery);
  if (account.isPending) return <Spinner label="Reading the account" />;
  if (account.isError) {
    return (
      <p role="alert" className="text-danger">
        {describeError(account.error)}
      </p>
    );
  }
  const { username, created_at: created, password_changed_at: changed } = account.data;
  return (
    <div className="flex flex-col gap-8">
      <p className="text-sm text-muted">
        The admin account was created {formatMoment(created)}. The password was last changed {formatMoment(changed)}.
      </p>
      <UsernameForm username={username} />
      <PasswordForm username={username} />
      <SignIns />
    </div>
  );
}

/** The profiles and the folders Tether.ai reads, as it found them. Nothing here can be changed in this version. */
function ProfilesTab() {
  const accounts = useQuery(accountsQuery);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-muted">
        These are the folders Tether.ai reads, one per profile. In this version it only reads them: it never writes to
        them. Give a profile a name of your own on the{" "}
        <Link to="/accounts" className="text-accent underline">
          Accounts
        </Link>{" "}
        screen.
      </p>
      {accounts.isPending && <Spinner label="Reading the profiles" />}
      {accounts.isError && (
        <p role="alert" className="text-danger">
          {describeError(accounts.error)}
        </p>
      )}
      {accounts.isSuccess &&
        (accounts.data.length === 0 ? (
          <p className="text-muted">No agent profiles were found on this machine.</p>
        ) : (
          <div className="overflow-x-auto">
            <Table aria-label="Profiles and their folders">
              <thead>
                <tr>
                  <Th>Agent</Th>
                  <Th>Profile</Th>
                  <Th>Folder</Th>
                  <Th>Sessions</Th>
                </tr>
              </thead>
              <tbody>
                {accounts.data.map((account) => (
                  <tr key={account.id}>
                    <Td>
                      <span className="flex items-center gap-2">
                        <AgentMark agent={account.agent} />
                        {account.agent_name}
                      </span>
                    </Td>
                    <Td>
                      {accountTitle(account) === account.root ? (
                        <span className="text-muted">No label</span>
                      ) : (
                        accountTitle(account)
                      )}
                      <div className="text-xs text-muted">{kindText(account.kind)}</div>
                    </Td>
                    <Td className="font-mono text-xs break-all">{account.root}</Td>
                    <Td>{formatCount(account.sessions)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        ))}
    </div>
  );
}

/** `/settings`: the admin account, and the profiles and paths read-only (SDD 13.2). */
export function SettingsPage() {
  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4">
      <h1 className="text-xl font-semibold">Settings</h1>
      <Tabs
        label="Settings sections"
        items={[
          { value: "account", label: "Account", content: <AccountTab /> },
          { value: "profiles", label: "Profiles and paths", content: <ProfilesTab /> },
        ]}
      />
    </div>
  );
}
