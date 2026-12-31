import * as Menu from "@radix-ui/react-dropdown-menu";
import { Check } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { components } from "../../api/schema";
import { agentName } from "../../lib/agents";
import { formatCount, projectName } from "../../lib/format";
import { activeFilterCount, daysAgo, RANGE_PRESETS, rangeLabel, type SessionSearch } from "../../lib/sessions";
import { AgentMark } from "../agent-mark";
import { Button } from "../ui/button";
import { Chip } from "../ui/chip";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";

type Facet = components["schemas"]["FacetValue"];
type Facets = components["schemas"]["FacetsBody"];
type Kind = "agent" | "account" | "project" | "model";

interface FilterChipsProps {
  search: SessionSearch;
  /** What each filter can be, given the other filters that are on. */
  facets: Facets | undefined;
  /** What each filter can be when none is on: the names of chosen values that no longer fit. */
  everything: Facets | undefined;
  onChange: (next: SessionSearch) => void;
}

const ITEM =
  "flex cursor-pointer items-center gap-2 rounded-control px-2 py-1.5 text-body outline-none data-[highlighted]:bg-hover";

/**
 * The values that fit the other filters, and the chosen ones that do not (another filter changed, or a shared link had
 * them), so they can be taken off.
 */
function withSelected(
  selected: readonly string[],
  fitting: readonly Facet[] = [],
  all: readonly Facet[] = [],
): Facet[] {
  const known = new Set(fitting.map((facet) => facet.value));
  const others = selected.filter((value) => !known.has(value));
  return [
    ...fitting,
    ...others.map((value) => ({ value, count: 0, name: all.find((facet) => facet.value === value)?.name ?? null })),
  ];
}

/** What a chip says: its "any" wording when nothing is chosen, the value when one is, a count when several. */
function summary(anyLabel: string, chosen: readonly string[], one: (value: string) => string, many: string): string {
  if (chosen.length === 0) return anyLabel;
  const [first] = chosen;
  return chosen.length === 1 && first !== undefined ? one(first) : `${String(chosen.length)} ${many}`;
}

function MenuChip({
  label,
  selected = false,
  chevron,
  filtered,
  host,
  children,
}: {
  label: string;
  selected?: boolean;
  chevron?: boolean;
  /** A value is chosen: the chip gets a dark edge, so you can see it is doing something. */
  filtered: boolean;
  host: HTMLElement | null;
  children: ReactNode;
}) {
  return (
    <Menu.Root>
      <Menu.Trigger asChild>
        <Chip
          menu
          selected={selected}
          {...(chevron === undefined ? {} : { chevron })}
          className={filtered && !selected ? "border-ink" : ""}
        >
          {label}
        </Chip>
      </Menu.Trigger>
      <Menu.Portal container={host}>
        <Menu.Content
          align="start"
          sideOffset={6}
          className="z-20 max-h-80 min-w-56 overflow-auto rounded-panel border border-line bg-surface p-1"
        >
          {children}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}

/** One facet as a menu of checkboxes: tick several, and the list stays open until you close it. */
function FacetItems({
  facets,
  selected,
  label,
  mark,
  empty,
  onToggle,
}: {
  facets: readonly Facet[];
  selected: readonly string[];
  label: (facet: Facet) => string;
  mark?: (facet: Facet) => ReactNode;
  /** What the menu says when there is nothing to tick. */
  empty: string;
  onToggle: (value: string) => void;
}) {
  if (facets.length === 0) {
    return (
      <Menu.Item disabled className="px-2 py-1.5 text-body text-quiet outline-none">
        {empty}
      </Menu.Item>
    );
  }
  return facets.map((facet) => (
    <Menu.CheckboxItem
      key={facet.value}
      checked={selected.includes(facet.value)}
      onCheckedChange={() => {
        onToggle(facet.value);
      }}
      onSelect={(event) => {
        event.preventDefault();
      }}
      title={facet.value}
      className={ITEM}
    >
      <span className="flex size-4 shrink-0 items-center justify-center">
        <Menu.ItemIndicator>
          <Check aria-hidden="true" className="size-4" />
        </Menu.ItemIndicator>
      </span>
      {mark?.(facet)}
      <span className="min-w-0 flex-1 truncate">{label(facet)}</span>
      {facet.count > 0 && <span className="text-label text-quiet tabular-nums">{formatCount(facet.count)}</span>}
    </Menu.CheckboxItem>
  ));
}

/**
 * The filters of the sessions screen as the design's row of chips: agent, account, project, period and model. Each
 * offers only what the other filters leave something of.
 */
export function FilterChips({ search, facets, everything, onChange }: FilterChipsProps) {
  const [host, setHost] = useState<HTMLDivElement | null>(null);
  const [rangeOpen, setRangeOpen] = useState(false);
  const [draft, setDraft] = useState<{ after: string; before: string }>({ after: "", before: "" });

  const toggle = (kind: Kind) => (value: string) => {
    const current = search[kind];
    onChange({ ...search, [kind]: current.includes(value) ? current.filter((v) => v !== value) : [...current, value] });
  };
  const agents = withSelected(search.agent, facets?.agents, everything?.agents);
  const accounts = withSelected(search.account, facets?.accounts, everything?.accounts);
  const projects = withSelected(search.project, facets?.projects, everything?.projects);
  const models = withSelected(search.model, facets?.models, everything?.models);
  const nameOf = (facet: Facet) => facet.name ?? agentName(facet.value);
  const period =
    search.before === undefined && search.after === undefined
      ? "any"
      : search.before === undefined
        ? String(RANGE_PRESETS.find((days) => daysAgo(days) === search.after) ?? "custom")
        : "custom";
  const empty =
    facets === undefined
      ? "Loading…"
      : activeFilterCount(search) > 0
        ? "Nothing fits the other filters"
        : "Nothing to choose from";
  const newest = facets?.newest?.slice(0, 10) ?? "";
  const presets = RANGE_PRESETS.filter(
    (days) => facets === undefined || daysAgo(days) <= newest || period === String(days),
  );

  function openRange() {
    setDraft({ after: search.after ?? "", before: search.before ?? "" });
    setRangeOpen(true);
  }

  function applyRange(after: string, before: string) {
    onChange({ ...search, after: after === "" ? undefined : after, before: before === "" ? undefined : before });
    setRangeOpen(false);
  }

  return (
    <div ref={setHost} className="flex flex-wrap items-center gap-2">
      <MenuChip
        label={summary(
          "All agents",
          search.agent,
          (value) => agents.find((f) => f.value === value)?.name ?? agentName(value),
          "agents",
        )}
        selected={search.agent.length === 0}
        chevron={search.agent.length > 0}
        filtered={search.agent.length > 0}
        host={host}
      >
        <FacetItems
          facets={agents}
          selected={search.agent}
          label={nameOf}
          mark={(facet) => <AgentMark agent={facet.value} />}
          empty={empty}
          onToggle={toggle("agent")}
        />
      </MenuChip>
      <MenuChip
        label={summary(
          "Any account",
          search.account,
          (value) => accounts.find((facet) => facet.value === value)?.name ?? value,
          "accounts",
        )}
        filtered={search.account.length > 0}
        host={host}
      >
        <FacetItems
          facets={accounts}
          selected={search.account}
          label={(facet) => facet.name ?? facet.value}
          empty={empty}
          onToggle={toggle("account")}
        />
      </MenuChip>
      <MenuChip
        label={summary("Any project", search.project, projectName, "projects")}
        filtered={search.project.length > 0}
        host={host}
      >
        <FacetItems
          facets={projects}
          selected={search.project}
          label={(facet) => projectName(facet.value)}
          empty={empty}
          onToggle={toggle("project")}
        />
      </MenuChip>
      <MenuChip label={rangeLabel(search)} filtered={period === "custom"} host={host}>
        <Menu.RadioGroup
          value={period}
          onValueChange={(value) => {
            if (value === "any") onChange({ ...search, after: undefined, before: undefined });
            else if (value !== "custom") onChange({ ...search, after: daysAgo(Number(value)), before: undefined });
          }}
        >
          <Menu.RadioItem value="any" className={ITEM}>
            <RadioMark />
            Any time
          </Menu.RadioItem>
          {presets.map((days) => (
            <Menu.RadioItem key={days} value={String(days)} className={ITEM}>
              <RadioMark />
              Last {days} days
            </Menu.RadioItem>
          ))}
        </Menu.RadioGroup>
        <Menu.Separator className="my-1 h-px bg-line" />
        <Menu.Item onSelect={openRange} className={ITEM}>
          <span className="size-4 shrink-0" />
          Custom range…
        </Menu.Item>
      </MenuChip>
      <MenuChip
        label={summary("Any model", search.model, (value) => value, "models")}
        filtered={search.model.length > 0}
        host={host}
      >
        <FacetItems
          facets={models}
          selected={search.model}
          label={(facet) => facet.value}
          empty={empty}
          onToggle={toggle("model")}
        />
      </MenuChip>
      <Chip
        selected={search.shared === true}
        disabled={facets?.shared === 0 && search.shared !== true}
        onClick={() => {
          onChange({ ...search, shared: search.shared === true ? undefined : true });
        }}
      >
        Shared with me
      </Chip>
      {activeFilterCount(search) > 0 && (
        <Button
          variant="quiet"
          size="xs"
          onClick={() => {
            onChange({
              ...search,
              agent: [],
              account: [],
              project: [],
              model: [],
              after: undefined,
              before: undefined,
              shared: undefined,
            });
          }}
        >
          Clear filters
        </Button>
      )}
      <Dialog
        open={rangeOpen}
        onOpenChange={setRangeOpen}
        title="Last active between"
        footer={
          <>
            <Button
              onClick={() => {
                applyRange("", "");
              }}
            >
              Clear
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                applyRange(draft.after, draft.before);
              }}
            >
              Apply
            </Button>
          </>
        }
      >
        <div className="grid grid-cols-2 gap-4">
          <Field
            type="date"
            label="From"
            value={draft.after}
            max={draft.before === "" ? undefined : draft.before}
            onChange={(event) => {
              setDraft({ ...draft, after: event.target.value });
            }}
          />
          <Field
            type="date"
            label="To"
            value={draft.before}
            min={draft.after === "" ? undefined : draft.after}
            onChange={(event) => {
              setDraft({ ...draft, before: event.target.value });
            }}
          />
        </div>
      </Dialog>
    </div>
  );
}

function RadioMark() {
  return (
    <span className="flex size-4 shrink-0 items-center justify-center">
      <Menu.ItemIndicator>
        <Check aria-hidden="true" className="size-4" />
      </Menu.ItemIndicator>
    </span>
  );
}
