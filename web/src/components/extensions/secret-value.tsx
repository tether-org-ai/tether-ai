import { Eye, EyeOff } from "lucide-react";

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
 * One value of an MCP server, masked as the index holds it. A masked value has a button that shows the clear value,
 * which the server reads from the agent's own file when asked: until then the page holds no clear value (FR-MCP-03).
 */
export function SecretValue({
  id,
  label,
  masked,
  state,
  onReveal,
  onHide,
}: {
  id: string;
  /** What the value is, for the button's name: "API_KEY", "Authorization", "argument 3". */
  label: string;
  masked: string;
  state: SecretState;
  onReveal: (id: string) => void;
  onHide: () => void;
}) {
  const shown = state.shownId === id && state.value !== null;
  const busy = state.busyId === id;
  return (
    <span className="flex min-w-0 items-center gap-2">
      <code className="min-w-0 flex-1 font-mono text-sm break-all" data-secret={shown ? "clear" : undefined}>
        {shown ? state.value : masked}
      </code>
      {isMasked(masked) &&
        (shown ? (
          <Button variant="ghost" aria-label={`Hide ${label}`} onClick={onHide}>
            <EyeOff aria-hidden="true" className="size-4" />
            Hide
          </Button>
        ) : (
          <Button
            variant="ghost"
            aria-label={`Show ${label}`}
            disabled={busy}
            onClick={() => {
              onReveal(id);
            }}
          >
            {busy ? <Spinner label={`Reading ${label}`} /> : <Eye aria-hidden="true" className="size-4" />}
            Show
          </Button>
        ))}
    </span>
  );
}
