import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useEffect } from "react";

import { FileTree } from "../components/extensions/file-tree";
import { MatrixTable } from "../components/extensions/matrix-table";
import { StateMark } from "../components/extensions/state-cell";
import { Markdown } from "../components/sessions/markdown";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { agentName } from "../lib/agents";
import { placesOf, skillQuery, skillsMatrixQuery, splitFrontMatter } from "../lib/extensions";
import { ApiError, describeError } from "../lib/problem";

/** `/skills`: every skill by the place it lives in (SDD 13.2). */
export function SkillsPage() {
  const matrix = useQuery(skillsMatrixQuery);
  return (
    <div className="flex h-full flex-col gap-4">
      <h1 className="text-xl font-semibold">Skills</h1>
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
      {matrix.isSuccess &&
        (matrix.data.rows.length === 0 ? (
          <p className="text-muted">No skills were found in the folders of your agents.</p>
        ) : (
          <MatrixTable
            matrix={matrix.data}
            noun="skills"
            linkTo={(name, place) => ({ to: "/skills/$name", name, place })}
          />
        ))}
    </div>
  );
}

function SkillBody({ skillKey }: { skillKey: string }) {
  const skill = useQuery(skillQuery(skillKey));
  if (skill.isPending) return <Spinner label="Opening the skill" />;
  if (skill.isError)
    return (
      <p role="alert" className="text-danger">
        {describeError(skill.error)}
      </p>
    );
  const s = skill.data;
  const parts = s.skill_md === null ? null : splitFrontMatter(s.skill_md);
  return (
    <div className="flex flex-col gap-6">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-4">
        <div>
          <dt className="text-xs text-muted">Agent</dt>
          <dd>{agentName(s.agent) === s.agent ? s.agent_name : agentName(s.agent)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Scope</dt>
          <dd>{s.project === null ? s.scope : `${s.scope} · ${s.project}`}</dd>
        </div>
        <div className="col-span-2">
          <dt className="text-xs text-muted">Folder</dt>
          <dd className="truncate font-mono text-xs" title={s.path}>
            {s.path}
          </dd>
        </div>
      </dl>
      {s.description !== null && <p>{s.description}</p>}
      {!s.exists && (
        <p role="alert" className="text-warn">
          This folder is not on disk any more. The index will drop it at the next scan.
        </p>
      )}
      <section aria-labelledby="skill-md">
        <h2 id="skill-md" className="mb-2 text-base font-semibold">
          SKILL.md
        </h2>
        {parts === null ? (
          <p className="text-muted">This skill has no SKILL.md.</p>
        ) : (
          <div className="flex flex-col gap-3">
            {parts.frontMatter !== null && (
              <details className="rounded-md border border-border bg-surface-2 text-sm">
                <summary className="cursor-pointer px-3 py-1.5 select-none">Front matter</summary>
                <pre className="overflow-auto border-t border-border px-3 py-2 font-mono text-xs whitespace-pre-wrap">
                  {parts.frontMatter}
                </pre>
              </details>
            )}
            <div className="rounded-lg border border-border bg-surface p-4">
              <Markdown>{parts.text}</Markdown>
            </div>
          </div>
        )}
      </section>
      <section aria-labelledby="skill-files">
        <h2 id="skill-files" className="mb-2 text-base font-semibold">
          Files
        </h2>
        <FileTree entries={s.tree} truncated={s.tree_truncated} />
      </section>
    </div>
  );
}

/** `/skills/$name`: one skill in the place chosen, with its SKILL.md rendered and its files (SDD 13.2). */
export function SkillDetailPage({ name, place }: { name: string; place: string | undefined }) {
  const matrix = useQuery(skillsMatrixQuery);
  const navigate = useNavigate();
  const places = matrix.data === undefined ? [] : placesOf(matrix.data, name);
  const chosen = places.find(({ column }) => column.id === place) ?? places[0];
  const chosenId = chosen?.column.id;

  // An address with no place, or one that is not a place of this skill, is made into the one that is shown.
  useEffect(() => {
    if (chosenId !== undefined && chosenId !== place) {
      void navigate({ to: "/skills/$name", params: { name }, search: { place: chosenId }, replace: true });
    }
  }, [chosenId, place, name, navigate]);

  if (matrix.isPending) return <Spinner label="Opening the skill" />;
  if (matrix.isError) {
    return (
      <p role="alert" className="text-danger">
        {matrix.error instanceof ApiError ? matrix.error.message : describeError(matrix.error)}
      </p>
    );
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4">
      <p className="text-sm">
        <Link to="/skills" className="text-muted hover:underline">
          Skills
        </Link>
      </p>
      <h1 className="text-xl font-semibold">{name}</h1>
      {chosen === undefined ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p>There is no skill with this name. It may have been removed.</p>
          <Link to="/skills" className="rounded-md border border-border px-3 py-1.5 text-sm">
            Back to skills
          </Link>
        </div>
      ) : (
        <>
          <nav aria-label="Places with this skill">
            <ul className="flex flex-wrap gap-2">
              {places.map(({ column, cell }) => (
                <li key={column.id}>
                  <Link
                    to="/skills/$name"
                    params={{ name }}
                    search={{ place: column.id }}
                    className="flex items-center gap-2 rounded-full border border-border px-3 py-1 text-sm hover:bg-surface-2 aria-[current=page]:border-accent aria-[current=page]:bg-accent-soft"
                  >
                    {column.label}
                    <StateMark state={cell.state} />
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          {chosen.cell.key !== null && chosen.cell.key !== undefined && <SkillBody skillKey={chosen.cell.key} />}
        </>
      )}
    </div>
  );
}
