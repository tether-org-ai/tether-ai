import { useEffect, useRef, useState } from "react";
import { useMessages } from "../../i18n";

/**
 * A command or a file, with a Copy button. The button has its own place beside the code, or below it where the code needs
 * the whole width, so it never covers a command. A command of one line wraps, so all of it can be read.
 */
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
    <div dir="ltr" className="code-block mb-4 flex flex-wrap items-start rounded-xl bg-night text-on-night sm:flex-nowrap">
      <pre tabIndex={0} data-lang={lang} className={`m-0! min-w-0 max-w-full grow overflow-x-auto px-4 py-3.5 font-mono text-[14px] leading-relaxed ${text.includes("\n") ? "" : "whitespace-pre-wrap wrap-anywhere"}`}>
        <code>{text}</code>
      </pre>
      {mounted && (
        <button
          type="button"
          onClick={copy}
          className="m-2 ml-auto shrink-0 rounded-lg border border-night-line bg-night px-3 py-1 text-[13px] text-on-night"
        >
          {label}
        </button>
      )}
    </div>
  );
}
