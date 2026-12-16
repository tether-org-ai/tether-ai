import { accountTitle, type Account } from "../../lib/accounts";
import { formatCount } from "../../lib/format";
import { Badge } from "../ui/badge";
import { LabelEditor } from "./label-editor";

/**
 * One profile as a row of its agent's panel: its label with a pencil to rename it, who it belongs to, where it lives,
 * how many sessions it holds, and whether Tether.ai may change it.
 */
export function ProfileRow({ account }: { account: Account }) {
  const title = accountTitle(account);
  return (
    <li
      aria-label={`${account.agent_name}: ${title}`}
      className="flex flex-wrap items-center gap-x-6 gap-y-[10px] border-rule px-5 py-4 not-first:border-t"
    >
      <div className="min-w-0 flex-[1_1_220px]">
        <LabelEditor account={account} />
        <div className="text-[13px] text-quiet">
          {account.email ?? account.display_name ?? "No account name on file"}
        </div>
      </div>
      <div
        className="min-w-0 flex-[1_1_260px] overflow-hidden font-mono text-code text-ellipsis whitespace-nowrap text-body-2"
        title={account.root}
      >
        {account.root}
      </div>
      <div className="flex-[0_0_110px] text-right tabular-nums">
        {formatCount(account.sessions)} {account.sessions === 1 ? "session" : "sessions"}
      </div>
      <div className="flex flex-[0_0_150px] justify-end">
        <Badge tone={account.writable ? "success" : "caution"}>
          {account.writable ? "Changes allowed" : "Read only for now"}
        </Badge>
      </div>
    </li>
  );
}
