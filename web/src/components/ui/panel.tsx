import type { ComponentProps } from "react";

import { cn } from "../../lib/cn";

/** A white box with a line round it and 10 px corners: the surface the design puts lists and details on. */
export function Panel({ className, ...rest }: ComponentProps<"div">) {
  return <div {...rest} className={cn("rounded-panel border border-line bg-surface", className)} />;
}
