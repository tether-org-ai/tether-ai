import type { components } from "../../api/schema";
import { activeFilterCount, type SessionSearch } from "../../lib/sessions";
import { formatCount, projectName } from "../../lib/format";
import { Button } from "../ui/button";

type Facet = components["schemas"]["FacetValue"];
type Kind = "agent" | "account" | "project" | "model";

interface FacetPanelProps {
  search: SessionSearch;
  facets: { agents: Facet[]; accounts: Facet[]; projects: Facet[]; models: Facet[] } | undefined;
  onChange: (next: SessionSearch) => void;
}

/** The facet's values with the ones already chosen (from the address) added, so a shared link shows its own filters. */
function withSelected(values: readonly Facet[], selected: readonly string[]): Facet[] {
  const known = new Set(values.map((facet) => facet.value));
  return [...values, ...selected.filter((value) => !known.has(value)).map((value) => ({ value, count: 0 }))];
}

function CheckGroup({
  legend,
  facets,
  selected,
  label,
  onToggle,
}: {
  legend: string;
  facets: readonly Facet[];
  selected: readonly string[];
  label: (facet: Facet) => string;
  onToggle: (value: string) => void;
}) {
  if (facets.length === 0) return null;
  return (
    <fieldset className="flex flex-col gap-1">
      <legend className="mb-1 text-xs font-semibold tracking-wide text-muted uppercase">{legend}</legend>
      {facets.map((facet) => (
        <label key={facet.value} title={facet.value} className="flex cursor-pointer items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={selected.includes(facet.value)}
            onChange={() => {
              onToggle(facet.value);
            }}
            className="size-4 shrink-0 accent-[var(--color-accent)]"
          />
          <span className="min-w-0 flex-1 truncate">{label(facet)}</span>
          {facet.count > 0 && <span className="text-xs text-muted tabular-nums">{formatCount(facet.count)}</span>}
        </label>
      ))}
    </fieldset>
  );
}

/** The filters of the sessions screen: agent, account, project, model and the date range (SDD 13.2). */
export function FacetPanel({ search, facets, onChange }: FacetPanelProps) {
  const toggle = (kind: Kind) => (value: string) => {
    const current = search[kind];
    onChange({ ...search, [kind]: current.includes(value) ? current.filter((v) => v !== value) : [...current, value] });
  };
  const count = activeFilterCount(search);

  return (
    <aside aria-label="Filters" className="flex w-full shrink-0 flex-col gap-5 md:w-60">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Filters{count > 0 && ` (${String(count)})`}</h2>
        <Button
          variant="ghost"
          disabled={count === 0}
          onClick={() => {
            onChange({
              ...search,
              agent: [],
              account: [],
              project: [],
              model: [],
              after: undefined,
              before: undefined,
            });
          }}
        >
          Clear
        </Button>
      </div>
      <CheckGroup
        legend="Agent"
        facets={withSelected(facets?.agents ?? [], search.agent)}
        selected={search.agent}
        label={(facet) => facet.name ?? facet.value}
        onToggle={toggle("agent")}
      />
      <CheckGroup
        legend="Account"
        facets={withSelected(facets?.accounts ?? [], search.account)}
        selected={search.account}
        label={(facet) => facet.value}
        onToggle={toggle("account")}
      />
      <CheckGroup
        legend="Project"
        facets={withSelected(facets?.projects ?? [], search.project)}
        selected={search.project}
        label={(facet) => projectName(facet.value)}
        onToggle={toggle("project")}
      />
      <CheckGroup
        legend="Model"
        facets={withSelected(facets?.models ?? [], search.model)}
        selected={search.model}
        label={(facet) => facet.value}
        onToggle={toggle("model")}
      />
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-xs font-semibold tracking-wide text-muted uppercase">Last active</legend>
        {(
          [
            ["after", "From"],
            ["before", "To"],
          ] as const
        ).map(([key, text]) => (
          <label key={key} className="flex items-center justify-between gap-2 text-sm">
            {text}
            <input
              type="date"
              value={search[key] ?? ""}
              max={key === "after" ? search.before : undefined}
              min={key === "before" ? search.after : undefined}
              onChange={(event) => {
                onChange({ ...search, [key]: event.target.value === "" ? undefined : event.target.value });
              }}
              className="rounded-md border border-border bg-surface px-2 py-1 text-sm"
            />
          </label>
        ))}
      </fieldset>
    </aside>
  );
}
