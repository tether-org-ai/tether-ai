import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useContext, useEffect, type ReactNode } from "react";

import { FileTree } from "../components/extensions/file-tree";
import { PluginNote, ReadOnlyButton } from "../components/extensions/read-only";
import { SKILL_WORDS, StateWord } from "../components/extensions/state-cell";
import { Markdown } from "../components/sessions/markdown";
import { AlertsSlot } from "../components/shell/alerts-slot";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { cn } from "../lib/cn";
import {
  descriptionOf,
  placesOf,
  skillQuery,
  skillsMatrixQuery,
  splitFrontMatter,
  type Column,
} from "../lib/extensions";
import { shortPath } from "../lib/format";
import { describeError } from "../lib/problem";

/** Whether a column's label is more than the profile: "Claude · global" says the agent itself. */
const namesAgent = (column: Column, agent: string) => column.label.startsWith(agent);

/** A place as the matrix heads it: the agent, then the profile in brackets. */
const placeName = (column: Column) => {
  const agent = column.agent_names[0];
  return agent === undefined || namesAgent(column, agent) ? column.label : `${agent} (${column.label})`;
};

/** The profile as the design names it in a sentence: its own name, without the plan in brackets. */
const profileName = (column: Column) => column.label.replace(/\s*\(.*\)$/, "");

/** The copy to make the others match, as the design words it: "Claude Code (Work)", or the label when it has the agent. */
const targetName = (column: Column) => {
  const agent = column.agent_names[0];
  return agent === undefined || namesAgent(column, agent) ? column.label : `${agent} (${profileName(column)})`;
};

/** What is shown instead of the skill: a title, why, and the way back. */
function Instead({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <div role="alert" className="flex flex-col items-start gap-3 px-8 pt-7">
      <h1 className="font-display text-page-title font-semibold">{title}</h1>
      <p className="text-quiet">{children}</p>
      <div className="flex gap-2">
        {action}
        <Link
          to="/skills"
          className="inline-flex h-10 items-center rounded-button border border-control-edge bg-surface px-4 font-medium"
        >
          Back to skills
        </Link>
      </div>
    </div>
  );
}

/** `/skills/$name`: one skill, with its SKILL.md, its files and the places it is in (SDD 13.2). */
export function SkillPage({ name, place }: { name: string; place?: string }) {
  const alerts = useContext(AlertsSlot);
  const navigate = useNavigate();
  const matrix = useQuery(skillsMatrixQuery);
  const places = matrix.data === undefined ? [] : placesOf(matrix.data, name);
  const chosen = places.find(({ column }) => column.id === place) ?? places[0];
  const chosenId = chosen?.column.id;
  const key = chosen?.cell.key ?? null;
  const skill = useQuery({ ...skillQuery(key ?? ""), enabled: key !== null });

  // An address with no place, or one that is not a place of this skill, is made into the one that is shown.
  useEffect(() => {
    if (chosenId !== undefined && chosenId !== place) {
      void navigate({ to: "/skills/$name", params: { name }, search: { place: chosenId }, replace: true });
    }
  }, [chosenId, place, name, navigate]);

  if (matrix.isPending) {
    return (
      <div className="px-8 pt-7">
        <Spinner label="Opening the skill" />
      </div>
    );
  }
  if (matrix.isError) {
    return (
      <Instead
        title="The skill could not be opened"
        action={
          <Button
            onClick={() => {
              void matrix.refetch();
            }}
          >
            Try again
          </Button>
        }
      >
        {describeError(matrix.error)}
      </Instead>
    );
  }
  if (chosen === undefined) {
    return <Instead title="Skill not found">There is no skill with this name. It may have been removed.</Instead>;
  }

  const s = skill.data;
  const description = s?.description ?? descriptionOf(matrix.data, name);
  const differing = places.filter(({ cell }) => cell.state === "differs").map(({ column }) => placeName(column));
  const parts = s?.skill_md == null ? null : splitFrontMatter(s.skill_md);

  return (
    <div className="flex h-full flex-col">
      <header className="flex shrink-0 flex-col gap-[14px] border-b border-line bg-surface px-8 pt-6 pb-5">
        <Link to="/skills" className="w-fit text-[13px] text-quiet hover:underline">
          Skills
        </Link>
        <div className="flex flex-wrap items-start gap-4">
          <div className="min-w-[320px] flex-1">
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="font-display text-viewer-title font-semibold wrap-anywhere">{name}</h1>
              <Badge tone="caution">Beta</Badge>
              <span className="text-[13px] text-quiet">Read-only for now</span>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-quiet">
              <span className="text-ink">{placeName(chosen.column)}</span>
              {s !== undefined && (
                <span title={s.path} className="font-mono text-code wrap-anywhere">
                  {shortPath(s.path)}
                </span>
              )}
              <PluginNote plugin={s?.plugin ?? null} />
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <ReadOnlyButton size="viewer">Make all copies match {targetName(chosen.column)}</ReadOnlyButton>
            <ReadOnlyButton size="viewer">Compare copies</ReadOnlyButton>
            <ReadOnlyButton size="viewer">Copy to…</ReadOnlyButton>
            <ReadOnlyButton size="viewer" variant="danger">
              Remove
            </ReadOnlyButton>
          </div>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-8 pt-6 pb-10">
        <div className="flex max-w-[1300px] flex-wrap items-start gap-6">
          <div className="flex min-w-0 flex-[999_1_440px] flex-col gap-4">
            <div className="empty:hidden">{alerts}</div>
            {description !== null && <p className="leading-[22px] text-body-2">{description}</p>}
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
            {s !== undefined && !s.exists && (
              <p role="alert" className="text-caution-fg">
                This folder is not on disk any more. The index will drop it at the next scan.
              </p>
            )}
            {s !== undefined && parts === null && <p className="text-quiet">This skill has no SKILL.md.</p>}
            {parts !== null && (
              <section
                aria-labelledby="skill-md"
                className="flex min-w-0 flex-col gap-4 rounded-panel border border-line bg-surface p-6"
              >
                <h2 id="skill-md" className="font-mono text-code text-quiet">
                  SKILL.md
                </h2>
                {parts.frontMatter !== null && (
                  <pre className="overflow-auto rounded-button bg-page px-3 py-2 font-mono text-code whitespace-pre-wrap">
                    {parts.frontMatter}
                  </pre>
                )}
                <Markdown>{parts.text}</Markdown>
              </section>
            )}
          </div>
          <div className="flex min-w-0 flex-[1_1_240px] flex-col gap-4">
            <nav aria-label="Places" className="rounded-panel border border-line bg-surface p-5">
              <h2 className="mb-2 text-[13px] font-semibold">Places</h2>
              <ul className="-mx-2 list-none">
                {places.map(({ column, cell }) => (
                  <li key={column.id}>
                    <Link
                      to="/skills/$name"
                      params={{ name }}
                      search={{ place: column.id }}
                      replace
                      title={column.path}
                      className={cn(
                        "flex items-center justify-between gap-3 rounded-control px-2 py-1.5 text-[13px]",
                        column.id === chosenId ? "bg-selected font-medium" : "hover:bg-hover",
                      )}
                    >
                      <span className="min-w-0 wrap-anywhere">{placeName(column)}</span>
                      <span className="shrink-0">
                        <StateWord state={cell.state} words={SKILL_WORDS} />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
            {s !== undefined && (
              <div className="rounded-panel border border-line bg-surface p-5">
                <h2 className="mb-2 text-[13px] font-semibold">Files</h2>
                <FileTree entries={s.tree} truncated={s.tree_truncated} />
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
