import { useVirtualizer } from "@tanstack/react-virtual";
import { useEffect, useRef, type ReactNode } from "react";

import { cn } from "../../lib/cn";

interface VirtualRowsProps {
  /** How many rows there are. Only the ones in view (and a few more) are rendered. */
  count: number;
  /** A row's height in pixels. Rows are all the same height, so scrolling needs no measuring. */
  rowHeight: number;
  /** One row. The caller gives it `role="row"`; this places it. */
  renderRow: (index: number) => ReactNode;
  /** Called when the last rows come into view, to load more. */
  onNearEnd?: () => void;
  /** How many rows from the end counts as near. */
  nearEnd?: number;
  className?: string;
}

/**
 * A scrolling list that renders a window of its rows (TanStack Virtual), so a 10,000-row table costs what a screenful
 * does (NFR-PERF-03). It is the `rowgroup` of a table: the caller puts the header and the `role="table"` around it.
 */
export function VirtualRows({ count, rowHeight, renderRow, onNearEnd, nearEnd = 20, className }: VirtualRowsProps) {
  const scroller = useRef<HTMLDivElement>(null);
  // The React Compiler cannot memoize this hook's functions, so it skips this component: that is the safe outcome.
  // eslint-disable-next-line react-hooks/incompatible-library
  const virtualizer = useVirtualizer({
    count,
    getScrollElement: () => scroller.current,
    estimateSize: () => rowHeight,
    overscan: 8,
  });
  const items = virtualizer.getVirtualItems();
  const last = items[items.length - 1]?.index ?? -1;

  useEffect(() => {
    if (onNearEnd !== undefined && count > 0 && last >= count - nearEnd) onNearEnd();
  }, [last, count, nearEnd, onNearEnd]);

  return (
    <div ref={scroller} role="rowgroup" className={cn("min-h-0 flex-1 overflow-auto", className)}>
      <div style={{ height: virtualizer.getTotalSize() }} className="relative w-full">
        {items.map((item) => (
          <div
            key={item.key}
            style={{ height: item.size, transform: `translateY(${String(item.start)}px)` }}
            className="absolute top-0 left-0 w-full"
          >
            {renderRow(item.index)}
          </div>
        ))}
      </div>
    </div>
  );
}
