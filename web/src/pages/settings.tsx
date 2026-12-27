import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { AgentMark } from "../components/agent-mark";
import { RebuildIndexButton } from "../components/rebuild-index-button";
import { Page } from "../components/shell/page";
import { PasswordForm, UsernameForm } from "../components/settings/change-forms";
import { SignIns } from "../components/settings/sign-ins";
import { ThemeChoice } from "../components/settings/theme-choice";
import { Spinner } from "../components/ui/spinner";
import { Table, Td, Th } from "../components/ui/table";
import { Tabs } from "../components/ui/tabs";
import { accountTitle, accountsQuery, kindText } from "../lib/accounts";
import { adminAccountQuery } from "../lib/admin";
import { formatCount, formatMoment } from "../lib/format";
import { describeError } from "../lib/problem";

/** A section of Settings: a panel, its heading 16 px, as the design draws its panels. */
const PANEL = "rounded-panel border border-line bg-surface p-5";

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
    <div className="flex flex-col gap-5">
      <p className="text-meta text-quiet">
        The admin account was created {formatMoment(created)}. The password was last changed {formatMoment(changed)}.
      </p>
      <div className={PANEL}>
        <UsernameForm username={username} />
      </div>
      <div className={PANEL}>
        <PasswordForm username={username} />
      </div>
      <div className={PANEL}>
        <SignIns />
      </div>
    </div>
  );
}

/** The profiles and the folders Tether.ai reads, as it found them. Nothing here can be changed in this version. */
function ProfilesTab() {
  const accounts = useQuery(accountsQuery);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-meta text-quiet">
        These are the folders Tether.ai reads, one per profile. It changes their files only when you apply a change, and
        keeps a copy first. The{" "}
        <Link to="/accounts" className="underline">
          Accounts
        </Link>{" "}
        screen shows whose they are.
      </p>
      {accounts.isPending && <Spinner label="Reading the profiles" />}
      {accounts.isError && (
        <p role="alert" className="text-danger">
          {describeError(accounts.error)}
        </p>
      )}
      {accounts.isSuccess &&
        (accounts.data.length === 0 ? (
          <p className="text-quiet">No agent profiles were found on this machine.</p>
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
                      {accountTitle(account)}
                      <div className="text-label text-quiet">{kindText(account.kind)}</div>
                    </Td>
                    <Td className="font-mono text-code break-all">{account.root}</Td>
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

/** Tether.ai's own copy of the sessions, and the way to make it again when it is damaged or looks wrong. */
function SearchIndexTab() {
  return (
    <div className={PANEL}>
      <h2 className="text-base font-semibold">Rebuild the index</h2>
      <p className="mt-1 mb-4 max-w-[70ch] text-meta text-quiet">
        The index is the list Tether.ai keeps of your sessions, so it can show and search them fast. Rebuild it when
        sessions are missing or a notice says it is damaged: Tether.ai empties it and reads every session again. Your
        agents&apos; sessions, your sign-in and your change history stay as they are.
      </p>
      <RebuildIndexButton />
    </div>
  );
}

/** `/settings`: the admin account, the theme, the profiles and paths read-only, and the search index (SDD 13.2). */
export function SettingsPage() {
  return (
    <Page title="Settings" width={1180}>
      <Tabs
        label="Settings sections"
        items={[
          { value: "account", label: "Account", content: <AccountTab /> },
          {
            value: "appearance",
            label: "Appearance",
            content: (
              <div className={PANEL}>
                <ThemeChoice />
              </div>
            ),
          },
          { value: "profiles", label: "Profiles and paths", content: <ProfilesTab /> },
          { value: "index", label: "Search index", content: <SearchIndexTab /> },
        ]}
      />
    </Page>
  );
}
