import type { HTMLAttributes, TdHTMLAttributes, ThHTMLAttributes } from "react";

import { cn } from "../../lib/cn";

export function Table({ className, ...rest }: HTMLAttributes<HTMLTableElement>) {
  return (
    <table
      {...rest}
      className={cn("w-full border-collapse text-left text-body [&_tbody_tr:hover]:bg-hover", className)}
    />
  );
}

export function Th({ className, ...rest }: ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      scope="col"
      {...rest}
      className={cn("border-b border-line px-4 py-3 text-label font-medium text-quiet", className)}
    />
  );
}

export function Tr({
  selected = false,
  className,
  ...rest
}: HTMLAttributes<HTMLTableRowElement> & { selected?: boolean }) {
  return (
    <tr {...rest} data-selected={selected || undefined} className={cn("data-[selected]:bg-selected", className)} />
  );
}

export function Td({ className, ...rest }: TdHTMLAttributes<HTMLTableCellElement>) {
  return <td {...rest} className={cn("border-b border-rule px-4 py-3 align-middle", className)} />;
}
