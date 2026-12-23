import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useEffect } from "react";

import { Aside } from "../components/extensions/aside";
import { FileTree } from "../components/extensions/file-tree";
import { MatrixTable } from "../components/extensions/matrix-table";
import { PluginNote, ReadOnlyButton } from "../components/extensions/read-only";
import { Legend, SKILL_WORDS } from "../components/extensions/state-cell";
import { Page } from "../components/shell/page";
import { Markdown } from "../components/sessions/markdown";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { placesOf, skillQuery, skillsMatrixQuery, splitFrontMatter, type Column, type Matrix } from "../lib/extensions";
import { describeError } from "../lib/problem";

/** Whether a column's label is more than the profile: "Claude · global" says the agent itself. */
const namesAgent = (column: Column, agent: string) => column.label.startsWith(agent);

/** A place as the matrix heads it: the agent, then the profile in brackets. */
const placeName = (column: Column) => {
  const agent = column.agent_names[0];
  return agent === undefined || namesAgent(column, agent) ? column.label : `${agent} (${column.label})`;
};

/** The copy to make the others match, as the design words it: "Claude Code (Work)", or the label when it has the agent. */
const targetName = (column: Column) => {
  const agent = column.agent_names[0];
  return agent === undefined || namesAgent(column, agent) ? column.label : `${agent} (${profileName(column)})`;
};

/** The profile as the design names it in a sentence: its own name, without the plan in brackets. */
const profileName = (column: Column) => column.label.replace(/\s*\(.*\)$/, "");

function descriptionOf(matrix: Matrix, name: string): string | null {
  const row = matrix.rows.find((candidate) => candidate.name === name);
  for (const cell of Object.values(row?.cells ?? {})) {
    const description = cell.detail?.description;
    if (typeof description === "string" && description !== "") return description;
  }
  return null;
}

function SkillAside({ matrix, name, place }: { matrix: Matrix; name: string; place: string }) {
  const places = placesOf(matrix, name);
  const chosen = places.find(({ column }) => column.id === place) ?? places[0];
  const key = chosen?.cell.key ?? null;
  const skill = useQuery({ ...skillQuery(key ?? ""), enabled: key !== null });
  const differing = places.filter(({ cell }) => cell.state === "differs").map(({ column }) => placeName(column));
  const s = skill.data;
  const parts = s?.skill_md == null ? null : splitFrontMatter(s.skill_md);

  return (
    <Aside label="Selected skill" closeTo="/skills" className="flex-[1_1_320px]">
      {chosen === undefined ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p>There is no skill with this name. It may have been removed.</p>
          <Link to="/skills" className="rounded-button border border-control-edge px-3 py-1.5">
            Back to skills
          </Link>
        </div>
      ) : (
        <>
          <div>
            <h2 className="pr-8 font-mono text-[17px] font-medium" title={s?.path}>
              {name}
            </h2>
            {(s?.description ?? descriptionOf(matrix, name)) !== null && (
              <p className="mt-1.5 leading-5 text-quiet">{s?.description ?? descriptionOf(matrix, name)}</p>
            )}
          </div>
          {differing.length > 0 && (
            <div className="rounded-button bg-caution-bg px-[14px] py-3 text-[13px] leading-5 text-caution-fg">
              {differing.length === 1
                ? `The ${differing[0] ?? ""} copy differs from the others.`
                : `The copies in ${differing.join(" and ")} differ from the others.`}
            </div>
          )}
          {skill.isPending && key !== null && <Spinner label="Opening the skill" />}
          {skill.isError && (
            <p role="alert" className="text-danger">
              {describeError(skill.error)}
            </p>
          )}
          {s !== undefined && (
            <>
              {!s.exists && (
                <p role="alert" className="text-caution-fg">
                  This folder is not on disk any more. The index will drop it at the next scan.
                </p>
              )}
              <div>
                <h3 className="mb-2 text-[13px] font-semibold">Files</h3>
                <FileTree entries={s.tree} truncated={s.tree_truncated} />
              </div>
            </>
          )}
          <div className="flex flex-col gap-2">
            <PluginNote plugin={s?.plugin ?? null} />
            <ReadOnlyButton variant="primary" className="h-auto min-h-10 py-2 whitespace-normal!">
              Make all copies match {targetName(chosen.column)}
            </ReadOnlyButton>
            <ReadOnlyButton>Compare copies</ReadOnlyButton>
            <div className="flex gap-2">
              <ReadOnlyButton className="flex-1">Copy to…</ReadOnlyButton>
              <ReadOnlyButton variant="danger" className="flex-1">
                Remove
              </ReadOnlyButton>
            </div>
          </div>
          {s !== undefined && parts !== null && (
            <details className="text-[13px]">
              <summary className="cursor-pointer text-quiet select-none">SKILL.md</summary>
              <div className="mt-3 flex flex-col gap-3">
                {parts.frontMatter !== null && (
                  <pre className="overflow-auto rounded-button bg-page px-3 py-2 font-mono text-code whitespace-pre-wrap">
                    {parts.frontMatter}
                  </pre>
                )}
                <Markdown>{parts.text}</Markdown>
              </div>
            </details>
          )}
        </>
      )}
    </Aside>
  );
}

/** `/skills`, and `/skills/$name` with that skill's row open beside the matrix (SDD 13.2). */
export function SkillsPage({ name, place }: { name?: string; place?: string }) {
  const matrix = useQuery(skillsMatrixQuery);
  const navigate = useNavigate();
  const places = matrix.data === undefined || name === undefined ? [] : placesOf(matrix.data, name);
  const chosenId = (places.find(({ column }) => column.id === place) ?? places[0])?.column.id;

  // An address with no place, or one that is not a place of this skill, is made into the one that is shown.
  useEffect(() => {
    if (name !== undefined && chosenId !== undefined && chosenId !== place) {
      void navigate({ to: "/skills/$name", params: { name }, search: { place: chosenId }, replace: true });
    }
  }, [chosenId, place, name, navigate]);

  const data = matrix.data;
  const differing = data?.rows.filter((row) => Object.values(row.cells).some((cell) => cell.state === "differs"));
  const subtitle =
    data === undefined
      ? undefined
      : `${String(data.rows.length)} ${data.rows.length === 1 ? "skill" : "skills"} in ${String(data.columns.length)} ${
          data.columns.length === 1 ? "place" : "places"
        }.${
          differing === undefined || differing.length === 0
            ? ""
            : ` ${String(differing.length)} ${differing.length === 1 ? "has copies that differ" : "have copies that differ"}.`
        }`;

  return (
    <Page
      title="Skills"
      beta
      subtitle={subtitle}
      width={1300}
      actions={
        <>
          <ReadOnlyButton>Show project skills</ReadOnlyButton>
          <ReadOnlyButton variant="primary">Copy skills</ReadOnlyButton>
        </>
      }
    >
      {matrix.isPending && <Spinner label="Reading the skills" />}
      {matrix.isError && (
        <div role="alert" className="flex flex-col items-start gap-2 text-danger">
          <p>{describeError(matrix.error)}</p>
          <Button
            onClick={() => {
              void matrix.refetch();
            }}
          >
            Try again
          </Button>
        </div>
      )}
      {data !== undefined &&
        (data.rows.length === 0 ? (
          <p className="text-quiet">No skills were found in the folders of your agents.</p>
        ) : (
          <>
            <Legend />
            <div className="flex flex-wrap items-start gap-6">
              <div className="box-content min-w-0 flex-[999_1_560px] overflow-x-auto rounded-panel border border-line bg-surface">
                <MatrixTable
                  matrix={data}
                  noun="skills"
                  heading="Skill"
                  words={SKILL_WORDS}
                  linkTo={(skill, column) => ({ to: "/skills/$name", name: skill, place: column })}
                  selected={name === undefined ? undefined : { name, place: chosenId }}
                  note={(row) => descriptionOf(data, row.name)}
                  noteClassName="text-[13px]"
                  profiles
                  selectColumn={false}
                  minWidth={640}
                />
              </div>
              {name !== undefined && <SkillAside matrix={data} name={name} place={chosenId ?? place ?? ""} />}
            </div>
          </>
        ))}
    </Page>
  );
}
