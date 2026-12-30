import { useQuery } from "@tanstack/react-query";

import { MatrixTable } from "../components/extensions/matrix-table";
import { ReadOnlyButton } from "../components/extensions/read-only";
import { Legend, SKILL_WORDS } from "../components/extensions/state-cell";
import { SyncGroups } from "../components/extensions/sync-groups";
import { Page } from "../components/shell/page";
import { Button } from "../components/ui/button";
import { Spinner } from "../components/ui/spinner";
import { descriptionOf, skillsMatrixQuery } from "../lib/extensions";
import { describeError } from "../lib/problem";

/** `/skills`: the matrix of skills by places. A skill opens as a page of its own, `/skills/$name` (SDD 13.2). */
export function SkillsPage() {
  const matrix = useQuery(skillsMatrixQuery);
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
            <div className="min-w-0 overflow-x-auto rounded-panel border border-line bg-surface">
              <MatrixTable
                matrix={data}
                noun="skills"
                heading="Skill"
                words={SKILL_WORDS}
                linkTo={(skill, column) => ({ to: "/skills/$name", name: skill, place: column })}
                note={(row) => descriptionOf(data, row.name)}
                noteClassName="text-[13px]"
                profiles
                selectColumn={false}
                minWidth={640}
              />
            </div>
          </>
        ))}
      <SyncGroups kind="skills" />
    </Page>
  );
}
