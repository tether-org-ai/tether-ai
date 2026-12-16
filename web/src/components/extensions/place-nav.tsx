import { Link } from "@tanstack/react-router";

import type { Cell, Column } from "../../lib/extensions";
import { StateMark } from "./state-cell";

interface Place {
  column: Column;
  cell: Cell;
}

/** The places that have a name, as links that choose which one the detail shows. The chosen one is the current page. */
export function PlaceNav({
  kind,
  name,
  places,
  label,
}: {
  kind: "skills" | "mcp";
  name: string;
  places: Place[];
  label: string;
}) {
  const style =
    "flex items-center gap-2 rounded-full border border-border px-3 py-1 text-sm hover:bg-surface-2 aria-[current=page]:border-accent aria-[current=page]:bg-accent-soft";
  return (
    <nav aria-label={label}>
      <ul className="flex flex-wrap gap-2">
        {places.map(({ column, cell }) => (
          <li key={column.id}>
            {kind === "skills" ? (
              <Link to="/skills/$name" params={{ name }} search={{ place: column.id }} className={style}>
                {column.label}
                <StateMark state={cell.state} />
              </Link>
            ) : (
              <Link to="/mcp/$name" params={{ name }} search={{ place: column.id }} className={style}>
                {column.label}
                <StateMark state={cell.state} />
              </Link>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
