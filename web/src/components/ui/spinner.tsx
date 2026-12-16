import { Loader2 } from "lucide-react";

/** A busy indicator with a text for screen readers. */
export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-quiet">
      <Loader2 aria-hidden="true" className="size-4 animate-spin" />
      <span>{label}…</span>
    </span>
  );
}
