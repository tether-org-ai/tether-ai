import type { components } from "../../api/schema";
import { agentName } from "../../lib/agents";
import { AgentMark } from "../agent-mark";
import { RebuildIndexButton } from "../rebuild-index-button";
import { Banner } from "../ui/banner";

type Warning = components["schemas"]["StatusWarning"];

/**
 * What needs attention: an adapter that is off, sessions that could not be read, a watcher
 * that fell back to a timer (SDD 13.2). Each line says what and which agent, in words. A scan that failed as a whole
 * comes with a button to rebuild the index, which is what helps when the index is damaged.
 */
export function Alerts({
  warnings,
  unreachable,
  eventsLost,
}: {
  warnings: readonly Warning[];
  unreachable: boolean;
  eventsLost: boolean;
}) {
  if (warnings.length === 0 && !unreachable && !eventsLost) return null;
  return (
    <section aria-label="Alerts">
      <ul className="flex flex-col gap-2">
        {unreachable && (
          <li>
            <Banner tone="danger">The status of Tether.ai could not be read. Is it still running?</Banner>
          </li>
        )}
        {eventsLost && (
          <li>
            <Banner tone="caution">
              Live updates are not arriving. What you see may be out of date until the connection returns.
            </Banner>
          </li>
        )}
        {warnings.map((warning) => (
          <li key={`${warning.code}:${warning.agent ?? ""}:${warning.message}`}>
            <Banner
              tone="caution"
              action={warning.code === "scan_crashed" ? <RebuildIndexButton size="sm" /> : undefined}
            >
              {warning.agent ? (
                <>
                  <AgentMark agent={warning.agent} className="mr-1 -my-0.5 inline-block align-middle" />
                  <strong>{agentName(warning.agent)}: </strong>
                </>
              ) : null}
              {warning.message}
            </Banner>
          </li>
        ))}
      </ul>
    </section>
  );
}
