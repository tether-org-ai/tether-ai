import type { SkillDetail } from "../../lib/extensions";

/**
 * The files of a skill folder, one per line in mono type, by their path from the folder: a file in a subfolder is
 * indented once, as the design has it. Links are marked, never followed; folders are not listed, their files are.
 */
export function FileTree({ entries, truncated }: { entries: SkillDetail["tree"]; truncated: boolean }) {
  const files = entries.filter((entry) => entry.kind !== "dir");
  if (files.length === 0) return <p className="text-[13px] text-quiet">The folder is empty.</p>;
  return (
    <>
      <ul aria-label="Files" className="m-0 list-none p-0 font-mono text-code leading-[26px]">
        {files.map((entry) => (
          <li key={entry.path} className={entry.path.includes("/") ? "pl-4" : undefined}>
            {entry.path}
            {entry.kind === "link" && <span className="font-sans text-[13px] text-quiet"> (link)</span>}
          </li>
        ))}
      </ul>
      {truncated && <p className="mt-2 text-[13px] text-quiet">Only the first {entries.length} entries are shown.</p>}
    </>
  );
}
