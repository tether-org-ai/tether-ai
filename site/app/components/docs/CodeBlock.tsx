import { useEffect, useRef, useState } from "react";
import { useMessages } from "../../i18n";

/** A command or a file, with a Copy button. */
export function CodeBlock({ code, lang }: { code: string; lang?: string }) {
  const text = code.replace(/\n+$/, "");
  const m = useMessages().docs;
  const [state, setState] = useState<"copy" | "copied" | "failed">("copy");
  const label = { copy: m.copy, copied: m.copied, failed: m.copyFailed }[state];
  // The button needs JavaScript, so it appears only once the page is running.
  const [mounted, setMounted] = useState(false);
  const timer = useRef(0);
  useEffect(() => {
    setMounted(true);
    return () => window.clearTimeout(timer.current);
  }, []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState("copy"), 2000);
  }

  return (
    <div dir="ltr" className="code-block relative mb-4 rounded-xl bg-night text-on-night">
      <pre tabIndex={0} data-lang={lang} className="m-0! overflow-x-auto px-4 py-3.5 pr-24 font-mono text-[14px] leading-relaxed">
        <code>{text}</code>
      </pre>
      {mounted && (
        <button
          type="button"
          onClick={copy}
          className="absolute top-2 right-2 rounded-lg border border-night-line bg-night px-3 py-1 text-[13px] text-on-night"
        >
          {label}
        </button>
      )}
    </div>
  );
}
