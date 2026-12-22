import { useVirtualizer } from "@tanstack/react-virtual";
import { useEffect, useLayoutEffect, useRef } from "react";

import type { Message, Slot } from "../../lib/messages";
import { describeError } from "../../lib/problem";
import { Button } from "../ui/button";
import { Spinner } from "../ui/spinner";
import { MessageView, type PruneChoice } from "./message-view";

const ESTIMATE = 160;

interface TimelineProps {
  total: number;
  at: (index: number) => Slot;
  /** Called with each index that comes into view, so its page is loaded. */
  want: (index: number) => void;
  /** What to call an agent's messages ("Claude"), as the design labels them. */
  speaker?: string | undefined;
  /** The message to mark, by id (a deep link). */
  highlightId?: string | undefined;
  /** An index to scroll to once, when the timeline opens (a deep link). */
  scrollTo?: number | undefined;
  /** Open at the latest message instead of the first. */
  startAtEnd?: boolean | undefined;
  /** Copy the address of a message (the "link to this message" button). */
  onCopyLink?: ((messageId: string) => void) | undefined;
  onEdit?: ((message: Message) => void) | undefined;
  /** Set while choosing what to leave out of a fork. */
  prune?: PruneChoice | undefined;
}

/**
 * The messages of the active path as a virtual list: only the ones in view are rendered, and each is measured, since
 * messages differ in height. A message whose page has not arrived yet shows as a placeholder of the same flow.
 */
export function Timeline({
  total,
  at,
  want,
  speaker,
  highlightId,
  scrollTo,
  startAtEnd = false,
  onCopyLink,
  onEdit,
  prune,
}: TimelineProps) {
  const scroller = useRef<HTMLDivElement>(null);
  // The React Compiler cannot memoize this hook's functions, so it skips this component: that is the safe outcome.
  // eslint-disable-next-line react-hooks/incompatible-library
  const virtualizer = useVirtualizer({
    count: total,
    getScrollElement: () => scroller.current,
    estimateSize: () => ESTIMATE,
    overscan: 4,
    gap: 12,
  });
  const items = virtualizer.getVirtualItems();
  const first = items[0]?.index;
  const last = items[items.length - 1]?.index;

  useEffect(() => {
    if (first === undefined || last === undefined) return;
    want(first);
    want(last);
  }, [first, last, want]);

  // Keep the latest message in view while pages arrive and rows are measured, and as a session in use grows. The
  // first time the reader touches the list, it is theirs: nothing moves it after that.
  const following = useRef(startAtEnd);
  useLayoutEffect(() => {
    const list = scroller.current;
    if (following.current && list !== null) list.scrollTop = list.scrollHeight;
  });
  const takeOver = () => {
    following.current = false;
  };

  // Scroll to a deep link's message once, and again if the link changes to another message.
  const scrolledTo = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (scrollTo === undefined || scrolledTo.current === scrollTo) return;
    scrolledTo.current = scrollTo;
    virtualizer.scrollToIndex(scrollTo, { align: "center" });
  }, [scrollTo, virtualizer]);

  return (
    <div
      ref={scroller}
      onWheel={takeOver}
      onTouchStart={takeOver}
      onPointerDown={takeOver}
      onKeyDown={takeOver}
      aria-label="Messages"
      role="feed"
      aria-busy={items.length === 0}
      className="min-h-0 flex-1 overflow-auto pb-10"
    >
      <div style={{ height: virtualizer.getTotalSize() }} className="relative w-full">
        {items.map((item) => {
          const slot = at(item.index);
          return (
            <div
              key={item.key}
              ref={virtualizer.measureElement}
              data-index={item.index}
              style={{ transform: `translateY(${String(item.start)}px)` }}
              className="absolute top-0 left-0 w-full"
            >
              {slot.state === "loaded" ? (
                <MessageView
                  message={slot.message}
                  speaker={speaker}
                  highlighted={slot.message.id === highlightId}
                  onCopyLink={onCopyLink}
                  onEdit={onEdit}
                  prune={prune}
                />
              ) : slot.state === "failed" ? (
                <div
                  role="alert"
                  className="flex items-center gap-3 rounded-panel border border-danger p-4 text-danger"
                >
                  <span>{describeError(slot.error)}</span>
                  <Button onClick={slot.retry}>Try again</Button>
                </div>
              ) : (
                <div className="p-4">
                  <Spinner label="Loading messages" />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
