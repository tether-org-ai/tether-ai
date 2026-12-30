import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";

import { systemStatusQuery } from "../../lib/auth";
import { buildPlan, undoNow, type Plan } from "../../lib/changes";
import { describeError } from "../../lib/problem";
import {
  removeGroup,
  saveGroup,
  SYNC_WORDS,
  syncQuery,
  type Group,
  type Place,
  type SyncKind,
  type SyncState,
} from "../../lib/sync";
import { PlanPreviewDialog } from "../changes/plan-preview-dialog";
import { Badge } from "../ui/badge";
import { Banner } from "../ui/banner";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";
import { Panel } from "../ui/panel";
import { Spinner } from "../ui/spinner";
import { Table, Td, Th, Tr } from "../ui/table";
import { useToast } from "../ui/use-toast";

const NOUNS: Record<SyncKind, { one: string; many: string; heading: string; plan: string }> = {
  skills: { one: "skill", many: "skills", heading: "Skill", plan: "skill_sync" },
  mcp: { one: "MCP server", many: "MCP servers", heading: "Server", plan: "mcp_sync" },
};

const TONES: Record<SyncState, "neutral" | "success" | "caution"> = {
  source: "neutral",
  same: "success",
  differs: "caution",
  missing: "caution",
  impossible: "neutral",
};

const placeName = (place: Place) => `${place.agent_name} (${place.path})`;

/** The place a profile id stands for, or the id itself when that profile is not on this computer. */
function nameOf(places: readonly Place[], profileId: string): string {
  const place = places.find((candidate) => candidate.profile_id === profileId);
  return place === undefined ? profileId : placeName(place);
}

function GroupCard({
  kind,
  group,
  places,
  writeBlocked,
  saveBlocked,
  onFix,
  onEdit,
  onRemove,
}: {
  kind: SyncKind;
  group: Group;
  places: readonly Place[];
  writeBlocked: string | undefined;
  saveBlocked: string | undefined;
  onFix: () => void;
  onEdit: () => void;
  onRemove: () => void;
}) {
  const reasons = [
    ...new Set(
      group.rows.flatMap((row) =>
        group.profiles.flatMap((id) => {
          const reason = row.cells[id]?.reason;
          return reason ? [`${row.item}: ${reason}`] : [];
        }),
      ),
    ),
  ];
  return (
    <section aria-label={`Group ${group.name}`}>
      <Panel className="flex flex-col gap-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-panel font-semibold">{group.name}</h3>
          <Badge tone={group.off === 0 ? "success" : "caution"}>
            {group.off === 0 ? "In sync" : `${String(group.off)} to fix`}
          </Badge>
          <span className="grow" />
          <Button
            size="sm"
            variant="primary"
            disabled={group.off === 0 || writeBlocked !== undefined}
            title={writeBlocked}
            onClick={onFix}
          >
            Fix drift
          </Button>
          <Button size="sm" disabled={saveBlocked !== undefined} title={saveBlocked} onClick={onEdit}>
            Edit
          </Button>
          <Button size="sm" variant="quiet" disabled={saveBlocked !== undefined} title={saveBlocked} onClick={onRemove}>
            Remove
          </Button>
        </div>
        <p className="text-meta text-quiet">Made like {nameOf(places, group.source)}.</p>
        <div className="min-w-0 overflow-x-auto">
          <Table aria-label={`${NOUNS[kind].many} in ${group.name}`}>
            <thead>
              <tr>
                <Th>{NOUNS[kind].heading}</Th>
                {group.profiles.map((id) => (
                  <Th key={id}>{nameOf(places, id)}</Th>
                ))}
              </tr>
            </thead>
            <tbody>
              {group.rows.map((row) => (
                <Tr key={row.item}>
                  <Td className="font-medium">{row.item}</Td>
                  {group.profiles.map((id) => {
                    const cell = row.cells[id];
                    return (
                      <Td key={id}>
                        {cell === undefined ? null : <Badge tone={TONES[cell.state]}>{SYNC_WORDS[cell.state]}</Badge>}
                      </Td>
                    );
                  })}
                </Tr>
              ))}
            </tbody>
          </Table>
        </div>
        {reasons.length === 0 ? null : (
          <ul className="space-y-1 text-meta text-quiet">
            {reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        )}
      </Panel>
    </section>
  );
}

function Choice({ label, checked, onChange }: { label: string; checked: boolean; onChange: () => void }) {
  return (
    <label className="flex items-center gap-2 text-body">
      <input type="checkbox" checked={checked} onChange={onChange} />
      {label}
    </label>
  );
}

/** A list with `value` put in, or taken out when it was there. */
const toggled = (list: readonly string[], value: string) =>
  list.includes(value) ? list.filter((item) => item !== value) : [...list, value];

/** Add a group, or change the one given. Mounted only while open, so its fields start from that group. */
function GroupDialog({
  kind,
  group,
  groups,
  places,
  onClose,
}: {
  kind: SyncKind;
  group: Group | null;
  groups: readonly Group[];
  places: readonly Place[];
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const sourceId = useId();
  const [name, setName] = useState(group?.name ?? "");
  const [source, setSource] = useState(group?.source ?? places[0]?.profile_id ?? "");
  const [others, setOthers] = useState<readonly string[]>(group?.profiles.filter((id) => id !== group.source) ?? []);
  const [items, setItems] = useState<readonly string[]>(group?.items ?? []);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const own = places.find((place) => place.profile_id === source)?.items ?? [];
  const offered = [...new Set([...own, ...items])].sort((a, b) => a.localeCompare(b));
  const targets = others.filter((id) => id !== source);
  const taken = group === null && groups.some((other) => other.name === name.trim());
  const ready = name.trim() !== "" && !taken && targets.length > 0 && items.length > 0;
  // A place the group names that is not on this computer stays in it unless it is taken out.
  const listed = [
    ...places.map((place) => place.profile_id),
    ...others.filter((id) => !places.some((place) => place.profile_id === id)),
  ];

  async function save() {
    setSaving(true);
    setError(null);
    try {
      await saveGroup(kind, name.trim(), { items: [...items], profiles: [source, ...targets], source });
      await queryClient.invalidateQueries({ queryKey: [kind, "sync"] });
      onClose();
    } catch (caught) {
      setError(caught);
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !saving) onClose();
      }}
      title={group === null ? "Add a sync group" : `Change the group “${group.name}”`}
      description="Saving a group changes no skill and no server. You see what differs, then decide to fix it."
      footer={
        <>
          <Button variant="quiet" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" busy={saving} disabled={!ready} onClick={() => void save()}>
            Save the group
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <Field
          label="Name"
          value={name}
          disabled={group !== null}
          error={taken ? "A group with this name exists. Change that one instead." : undefined}
          onChange={(event) => {
            setName(event.target.value);
          }}
        />
        <div className="flex flex-col gap-1">
          <label htmlFor={sourceId} className="text-meta font-medium">
            Source: the others are made like it
          </label>
          <select
            id={sourceId}
            value={source}
            onChange={(event) => {
              setSource(event.target.value);
              setItems([]);
            }}
            className="rounded-button border border-control-edge bg-surface p-2"
          >
            {listed.map((id) => (
              <option key={id} value={id}>
                {nameOf(places, id)}
              </option>
            ))}
          </select>
        </div>
        <fieldset className="flex flex-col gap-1">
          <legend className="text-meta font-medium">Keep the same in</legend>
          {listed
            .filter((id) => id !== source)
            .map((id) => (
              <Choice
                key={id}
                label={nameOf(places, id)}
                checked={others.includes(id)}
                onChange={() => {
                  setOthers(toggled(others, id));
                }}
              />
            ))}
        </fieldset>
        <fieldset className="flex max-h-56 flex-col gap-1 overflow-auto">
          <legend className="text-meta font-medium">{kind === "skills" ? "Skills" : "MCP servers"}</legend>
          {offered.length === 0 ? (
            <p className="text-meta text-quiet">The source has no {NOUNS[kind].one} of its own.</p>
          ) : (
            offered.map((item) => (
              <Choice
                key={item}
                label={item}
                checked={items.includes(item)}
                onChange={() => {
                  setItems(toggled(items, item));
                }}
              />
            ))
          )}
        </fieldset>
        {error === null ? null : (
          <Banner tone="danger">
            <span role="alert">{describeError(error)}</span>
          </Banner>
        )}
      </div>
    </Dialog>
  );
}

/** The sync groups of the Skills or MCP servers screen (SDD 10.3): the only thing on those screens that changes files. */
export function SyncGroups({ kind }: { kind: SyncKind }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const headingId = useId();
  const list = useQuery(syncQuery(kind));
  const status = useQuery(systemStatusQuery);
  const [editing, setEditing] = useState<{ group: Group | null } | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [fix, setFix] = useState<{ group: string; plan: Plan } | null>(null);
  const writeBlocked =
    status.data?.writes_enabled === true ? undefined : "Changing agent files is switched off on this server";
  const saveBlocked = status.data?.read_only === true ? "The server was started read-only" : undefined;

  async function planFix(group: string) {
    try {
      setFix({ group, plan: await buildPlan(NOUNS[kind].plan, { group }) });
    } catch (error) {
      toast.show(describeError(error), "error");
    }
  }

  async function remove(name: string) {
    try {
      await removeGroup(kind, name);
      await queryClient.invalidateQueries({ queryKey: [kind, "sync"] });
    } catch (error) {
      toast.show(describeError(error), "error");
    }
    setRemoving(null);
  }

  function fixed(operationId: string) {
    toast.show("Drift fixed", "info", {
      label: "Undo",
      onClick: () => {
        undoNow(operationId)
          .then(() => queryClient.invalidateQueries())
          .then(
            () => {
              toast.show("Put back as it was");
            },
            (error: unknown) => {
              toast.show(describeError(error), "error");
            },
          );
      },
    });
    void queryClient.invalidateQueries();
  }

  const data = list.data;
  return (
    <section aria-labelledby={headingId} className="mt-8 flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id={headingId} className="text-title font-semibold">
          Sync groups
        </h2>
        <span className="grow" />
        <Button
          disabled={data === undefined || saveBlocked !== undefined}
          title={saveBlocked}
          onClick={() => {
            setEditing({ group: null });
          }}
        >
          Add a group
        </Button>
      </div>
      <p className="text-body text-quiet">
        Keep chosen {NOUNS[kind].many} the same in several places. The source wins, and nothing is deleted.
      </p>
      {list.isPending && <Spinner label="Reading the sync groups" />}
      {list.isError && (
        <Banner tone="danger">
          <span role="alert">{describeError(list.error)}</span>
        </Banner>
      )}
      {data?.groups.map((group) => (
        <GroupCard
          key={group.name}
          kind={kind}
          group={group}
          places={data.places}
          writeBlocked={writeBlocked}
          saveBlocked={saveBlocked}
          onFix={() => void planFix(group.name)}
          onEdit={() => {
            setEditing({ group });
          }}
          onRemove={() => {
            setRemoving(group.name);
          }}
        />
      ))}
      {editing !== null && data !== undefined ? (
        <GroupDialog
          kind={kind}
          group={editing.group}
          groups={data.groups}
          places={data.places}
          onClose={() => {
            setEditing(null);
          }}
        />
      ) : null}
      {removing === null ? null : (
        <Dialog
          open
          onOpenChange={(open) => {
            if (!open) setRemoving(null);
          }}
          title={`Remove the group “${removing}”?`}
          footer={
            <>
              <Button
                variant="quiet"
                onClick={() => {
                  setRemoving(null);
                }}
              >
                Cancel
              </Button>
              <Button variant="danger" onClick={() => void remove(removing)}>
                Remove the group
              </Button>
            </>
          }
        >
          <p className="text-body">
            Tether.ai stops comparing these places. No {NOUNS[kind].one} is deleted or changed.
          </p>
        </Dialog>
      )}
      <PlanPreviewDialog
        key={fix?.plan.id}
        plan={fix?.plan ?? null}
        onClose={() => {
          setFix(null);
        }}
        onRebuild={() => {
          if (fix !== null) void planFix(fix.group);
        }}
        onApplied={fixed}
      />
    </section>
  );
}
