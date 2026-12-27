import { formatCount } from "../lib/format";
import type { Suggestion } from "../lib/suggestions";
import { AgentMark } from "./agent-mark";

/** What a suggestion says, in a list that is a row of its own: the value, what else it is known as, its sessions. */
export function SuggestionRow({ suggestion }: { suggestion: Suggestion }) {
  const { agent, label, detail, count } = suggestion;
  return (
    <span className="flex min-w-0 flex-1 items-center gap-3">
      {agent !== undefined && <AgentMark agent={agent} />}
      <span className="min-w-0 truncate font-mono text-code text-ink">{label}</span>
      {detail !== undefined && <span className="min-w-0 truncate text-label text-quiet">{detail}</span>}
      {count !== undefined && (
        <span className="ml-auto shrink-0 text-label text-quiet">
          {formatCount(count)} {count === 1 ? "session" : "sessions"}
        </span>
      )}
    </span>
  );
}
