import { useLocale, useMessages } from "../../i18n";
import { REPO } from "../../links";
import { arabicPages, page, textOf } from "../../site-map";
import { BetaBadge } from "../BetaBadge";
import { collectSections } from "./blocks";
import { PrevNext } from "./PrevNext";
import { Toc } from "./Toc";

/** A docs page: its title from the site map, "On this page" from its sections, then previous and next. */
export function DocPage({ id, children }: { id: string; children: React.ReactNode }) {
  const locale = useLocale();
  const m = useMessages().docs;
  const entry = page(id);
  const { title } = textOf(entry, locale);
  const file = locale === "ar" ? arabicPages.find((p) => p.id === `${id}-ar`)!.file : entry.file;
  return (
    <div className="flex min-w-0 flex-col min-[1200px]:grid min-[1200px]:grid-cols-[minmax(0,68ch)_220px] min-[1200px]:gap-12">
      <Toc sections={collectSections(children)} />
      <article data-pagefind-body className="doc min-w-0">
        <h1>
          {title}
          {entry.beta && <> <BetaBadge className="text-[15px]" /></>}
        </h1>
        {children}
        {/* Page furniture, kept out of search excerpts. */}
        <div data-pagefind-ignore>
          <PrevNext id={id} />
          <p className="mt-6 text-sm">
            <a href={`${REPO}/blob/main/site/app/${file}`}>{m.edit}</a>
          </p>
        </div>
      </article>
    </div>
  );
}
