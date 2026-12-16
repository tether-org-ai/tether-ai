import { AlertTriangle } from "lucide-react";

import type { components } from "../../api/schema";
import { agentName } from "../../lib/agents";
import { AgentMark } from "../agent-mark";

type Warning = components["schemas"]["StatusWarning"];

/**
 * What needs attention: untested agent versions, an adapter that is off, sessions that could not be read, a watcher
 * that fell back to a timer (SDD 13.2). Each line says what and which agent, in words.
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
    <section aria-label="Alerts" className="border-b border-border bg-surface-2 px-4 py-2 text-sm">
      <ul className="flex flex-col gap-1">
        {unreachable && (
          <li className="flex items-start gap-2 text-danger">
            <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span>The status of Tether.ai could not be read. Is it still running?</span>
          </li>
        )}
        {eventsLost && (
          <li className="flex items-start gap-2 text-warn">
            <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span>Live updates are not arriving. What you see may be out of date until the connection returns.</span>
          </li>
        )}
        {warnings.map((warning) => (
          <li
            key={`${warning.code}:${warning.agent ?? ""}:${warning.message}`}
            className="flex items-start gap-2 text-warn"
          >
            <AlertTriangle aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span>
              {warning.agent ? (
                <>
                  <AgentMark agent={warning.agent} className="mr-1 inline-block align-text-bottom" />
                  <strong>{agentName(warning.agent)}: </strong>
                </>
              ) : null}
              {warning.message}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
