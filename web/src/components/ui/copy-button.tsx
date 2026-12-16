import { Check, Copy } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "./button";
import { useToast } from "./use-toast";

/** Copies `text` to the clipboard and says so for two seconds. A browser that refuses gets a message, not silence. */
export function CopyButton({ text, label, compact = false }: { text: string; label: string; compact?: boolean }) {
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(
    () => () => {
      clearTimeout(timer.current);
    },
    [],
  );

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      toast.show("Could not copy. Select the text and copy it by hand.", "error");
      return;
    }
    setCopied(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      setCopied(false);
    }, 2_000);
  }

  if (compact) {
    // The design's copy button for a dark command box: 32 px, a slate square with a white icon and no word.
    return (
      <button
        type="button"
        aria-label={copied ? `${label}: copied` : label}
        onClick={() => {
          void copy();
        }}
        className="grid size-8 shrink-0 place-items-center rounded-control bg-rail-active text-white hover:bg-prune-edge"
      >
        {copied ? <Check aria-hidden="true" className="size-4" /> : <Copy aria-hidden="true" className="size-4" />}
      </button>
    );
  }

  return (
    <Button
      variant="secondary"
      aria-label={copied ? `${label}: copied` : label}
      onClick={() => {
        void copy();
      }}
    >
      {copied ? <Check aria-hidden="true" className="size-4" /> : <Copy aria-hidden="true" className="size-4" />}
      {copied ? "Copied" : "Copy"}
    </Button>
  );
}
