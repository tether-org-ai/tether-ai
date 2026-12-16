import * as Primitive from "@radix-ui/react-tabs";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface TabItem {
  value: string;
  label: string;
  content: ReactNode;
}

/** Tabs with arrow-key navigation and the right roles, from Radix. */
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
      <Primitive.List aria-label={label} className="flex gap-1 border-b border-border">
        {items.map((item) => (
          <Primitive.Trigger
            key={item.value}
            value={item.value}
            className={cn(
              "-mb-px border-b-2 border-transparent px-3 py-2 text-sm text-muted",
              "data-[state=active]:border-accent data-[state=active]:text-text",
            )}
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
