import { useRef } from "react";

type Props<T extends string> = {
  label: string;
  tabs: readonly { id: T; label: string }[];
  value: T;
  onChange: (id: T) => void;
  prefix: string;
  controls?: string;
};

/** A row of tabs. Arrow keys, Home and End move between them, and only the chosen one is in the tab order. */
export function Tabs<T extends string>({ label, tabs, value, onChange, prefix, controls }: Props<T>) {
  const list = useRef<HTMLDivElement>(null);
  const move = (event: React.KeyboardEvent, index: number) => {
    const last = tabs.length - 1;
    const target =
      event.key === "ArrowRight" ? (index === last ? 0 : index + 1)
      : event.key === "ArrowLeft" ? (index === 0 ? last : index - 1)
      : event.key === "Home" ? 0
      : event.key === "End" ? last
      : -1;
    if (target < 0) return;
    event.preventDefault();
    onChange(tabs[target]!.id);
    list.current?.querySelectorAll<HTMLElement>("[role=tab]")[target]?.focus();
  };
  return (
    <div ref={list} role="tablist" aria-label={label} className="inline-flex rounded-xl border border-line bg-chip p-1">
      {tabs.map((tab, i) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          id={`${prefix}-${tab.id}`}
          aria-selected={tab.id === value}
          aria-controls={tab.id === value ? controls : undefined}
          tabIndex={tab.id === value ? 0 : -1}
          onClick={() => onChange(tab.id)}
          onKeyDown={(event) => move(event, i)}
          className={`rounded-[9px] px-4 py-2 text-[15px] font-medium ${tab.id === value ? "bg-surface text-ink" : "text-quiet hover:text-ink"}`}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}
