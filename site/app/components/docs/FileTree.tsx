export type FileEntry = { name: string; note?: string; children?: FileEntry[] };

function Entries({ entries, nested }: { entries: FileEntry[]; nested?: boolean }) {
  return (
    <ul className={nested ? "m-0! list-none! border-s border-line ps-4!" : "m-0! list-none! p-0!"}>
      {entries.map((entry) => (
        <li key={entry.name}>
          <span dir="ltr" className="inline-block font-mono text-[14px]">{entry.name}</span>
          {entry.note && <span dir="auto" className="ms-3 text-sm text-quiet">{entry.note}</span>}
          {entry.children && <Entries entries={entry.children} nested />}
        </li>
      ))}
    </ul>
  );
}

export function FileTree({ label, entries }: { label: string; entries: FileEntry[] }) {
  return (
    <figure dir="ltr" aria-label={label} className="overflow-x-auto rounded-xl border border-line bg-surface px-4 py-3">
      <Entries entries={entries} />
    </figure>
  );
}
