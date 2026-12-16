import { File, Folder, Link2 } from "lucide-react";

import { formatBytes } from "../../lib/format";
import type { SkillDetail } from "../../lib/extensions";

/** The files of a skill folder, indented by depth. Links are shown, never followed. */
export function FileTree({ entries, truncated }: { entries: SkillDetail["tree"]; truncated: boolean }) {
  if (entries.length === 0) return <p className="text-sm text-muted">The folder is empty.</p>;
  return (
    <>
      <ul aria-label="Files" className="font-mono text-sm">
        {entries.map((entry) => {
          const parts = entry.path.split("/");
          const Icon = entry.kind === "dir" ? Folder : entry.kind === "link" ? Link2 : File;
          return (
            <li
              key={entry.path}
              style={{ paddingLeft: `${String((parts.length - 1) * 1.25)}rem` }}
              className="flex items-center gap-2 py-0.5"
            >
              <Icon aria-hidden="true" className="size-4 shrink-0 text-muted" />
              <span>{parts[parts.length - 1]}</span>
              {entry.kind === "link" && <span className="text-xs text-muted">(link)</span>}
              {entry.size !== null && <span className="ml-auto text-xs text-muted">{formatBytes(entry.size)}</span>}
            </li>
          );
        })}
      </ul>
      {truncated && <p className="mt-2 text-sm text-muted">Only the first {entries.length} entries are shown.</p>}
    </>
  );
}
