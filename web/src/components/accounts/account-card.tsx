import { accountTitle, kindText, type Account } from "../../lib/accounts";
import { formatCount } from "../../lib/format";
import { AgentMark } from "../agent-mark";
import { Badge } from "../ui/badge";
import { LabelEditor } from "./label-editor";

/** One profile: whose it is, where it lives, how much it holds, and its label, which can be edited in place. */
export function AccountCard({ account }: { account: Account }) {
  const title = accountTitle(account);
  return (
    <li className="rounded-lg border border-border bg-surface p-4">
      <article aria-label={`${account.agent_name}: ${title}`} className="flex flex-col gap-3">
        <header className="flex flex-wrap items-center gap-2">
          <AgentMark agent={account.agent} className="size-5" />
          <h2 className="text-base font-semibold">{account.agent_name}</h2>
          <Badge>{kindText(account.kind)}</Badge>
          <Badge tone={account.writable ? "ok" : "neutral"}>{account.writable ? "Writable" : "Read-only"}</Badge>
        </header>
        <LabelEditor account={account} />
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-4">
          {account.email !== null && <Fact label="Email" value={account.email} />}
          {account.display_name !== null && <Fact label="Name" value={account.display_name} />}
          <Fact label="Version" value={account.agent_version ?? "unknown"} />
          <Fact label="Sessions" value={formatCount(account.sessions)} />
          <div className="col-span-2 md:col-span-4">
            <dt className="text-xs text-muted">Folder</dt>
            <dd className="font-mono text-xs break-all">{account.root}</dd>
          </div>
        </dl>
      </article>
    </li>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="truncate" title={value}>
        {value}
      </dd>
    </div>
  );
}
