import { useMessages } from "../../i18n";
import type { SectionEntry } from "./blocks";

export function Toc({ sections }: { sections: SectionEntry[] }) {
  const m = useMessages().docs;
  if (sections.length === 0) return null;
  return (
    <nav aria-label={m.onThisPage} className="mb-8 self-start text-sm min-[1200px]:sticky min-[1200px]:top-[calc(var(--header-height)+24px)] min-[1200px]:order-2 min-[1200px]:mb-0">
      <p className="m-0 mb-1.5 font-semibold">{m.onThisPage}</p>
      <ul className="m-0 list-none p-0">
        {sections.map((s) => (
          <li key={s.id} className={s.level === 3 ? "ps-3" : undefined}>
            <a href={`#${s.id}`} className="block py-0.5 text-quiet no-underline hover:text-ink">
              {s.title}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
