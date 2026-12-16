import * as Primitive from "@radix-ui/react-tabs";
import type { ReactNode } from "react";

export interface TabItem {
  value: string;
  label: string;
  content: ReactNode;
}

/** Segmented tabs (a grey track, a white selected tab) with arrow-key navigation and the right roles, from Radix. */
export function Tabs({
  items,
  defaultValue,
  label,
  onValueChange,
}: {
  items: TabItem[];
  defaultValue?: string;
  label: string;
  onValueChange?: (value: string) => void;
}) {
  const first = items[0]?.value;
  return (
    <Primitive.Root defaultValue={defaultValue ?? first} onValueChange={onValueChange}>
      <Primitive.List aria-label={label} className="inline-flex rounded-[9px] bg-track p-[3px]">
        {items.map((item) => (
          <Primitive.Trigger
            key={item.value}
            value={item.value}
            className="h-[34px] rounded-[7px] px-3.5 text-body text-body-2 data-[state=active]:bg-surface data-[state=active]:font-medium data-[state=active]:text-ink"
          >
            {item.label}
          </Primitive.Trigger>
        ))}
      </Primitive.List>
      {items.map((item) => (
        <Primitive.Content key={item.value} value={item.value} className="pt-4">
          {item.content}
        </Primitive.Content>
      ))}
    </Primitive.Root>
  );
}
