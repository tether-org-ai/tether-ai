import { Lock } from "lucide-react";

import { isMasked } from "../../lib/extensions";
import { Button } from "../ui/button";
import { Spinner } from "../ui/spinner";

export interface SecretState {
  /** Which value is shown in clear, or null. Only one at a time. */
  shownId: string | null;
  value: string | null;
  /** Which one is being fetched. */
  busyId: string | null;
}

/**
 * One value of an MCP server, masked as the index holds it. A masked value has a button that reveals the clear value,
 * which the server reads from the agent's own file when asked: until then the page holds no clear value (FR-MCP-03).
 * With a `name` it is the design's grey strip (lock, name, value, Reveal); without, it sits in a line of text.
 */
export function SecretValue({
  id,
  label,
  name,
  masked,
  state,
  onReveal,
  onHide,
}: {
  id: string;
  /** What the value is, for the button's name: "API_KEY", "Authorization", "argument 3". */
  label: string;
  /** The variable or header it belongs to, shown before the value in the grey strip. */
  name?: string;
  masked: string;
  state: SecretState;
  onReveal: (id: string) => void;
  onHide: () => void;
}) {
  const shown = state.shownId === id && state.value !== null;
  const busy = state.busyId === id;
  const value = (
    <code
      className="min-w-0 font-mono tracking-[1px] break-all text-body-2"
      data-secret={shown ? "clear" : undefined}
      style={shown ? { letterSpacing: 0 } : undefined}
    >
      {shown ? state.value : masked}
    </code>
  );
  const button = isMasked(masked) ? (
    shown ? (
      <Button size="xs" className="ml-auto rounded-control!" aria-label={`Hide ${label}`} onClick={onHide}>
        Hide
      </Button>
    ) : (
      <Button
        size="xs"
        className="ml-auto rounded-control!"
        aria-label={`Reveal ${label}`}
        disabled={busy}
        onClick={() => {
          onReveal(id);
        }}
      >
        {busy ? <Spinner label={`Reading ${label}`} /> : "Reveal"}
      </Button>
    )
  ) : null;
  if (name === undefined) {
    return (
      <span className="flex min-w-0 flex-wrap items-center gap-[10px]">
        {value}
        {button}
      </span>
    );
  }
  return (
    <span className="flex flex-wrap items-center gap-[10px] rounded-button bg-page px-[14px] py-[10px] text-[13px]">
      <Lock aria-hidden="true" className="size-4 shrink-0 text-quiet" />
      <code className="font-mono text-code">{name}</code>
      {value}
      {button}
    </span>
  );
}
