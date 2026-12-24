import { useMessages } from "../i18n";

/** Says that a feature is a beta. Put a space before it in a heading, so the heading reads as two words. */
export function BetaBadge({ className = "text-[13px]" }: { className?: string }) {
  return (
    <span className={`inline-block rounded-full border border-warn/40 bg-warn/10 px-[0.6em] py-[0.15em] align-middle font-sans leading-[1.4] font-medium tracking-normal whitespace-nowrap text-warn ${className}`}>
      {useMessages().beta}
    </span>
  );
}
