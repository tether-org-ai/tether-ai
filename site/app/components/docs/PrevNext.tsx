import { Link } from "react-router";
import { useLocale, useMessages } from "../../i18n";
import { prevNext } from "../../site-map";

export function PrevNext({ id }: { id: string }) {
  const locale = useLocale();
  const m = useMessages().docs;
  const { prev, next } = prevNext(id, locale);
  if (!prev && !next) return null;
  const box = "flex flex-col rounded-xl border border-line bg-surface px-4 py-3 !text-ink !no-underline hover:border-track";
  return (
    <nav aria-label={m.prevNext} className="mt-14 grid gap-3 sm:grid-cols-2">
      {prev ? (
        <Link to={prev.to} className={box}>
          <span className="text-sm text-quiet">{m.previous}</span>
          <span className="font-semibold">{prev.title}</span>
        </Link>
      ) : (
        <span />
      )}
      {next && (
        <Link to={next.to} className={`${box} sm:items-end`}>
          <span className="text-sm text-quiet">{m.next}</span>
          <span className="font-semibold">{next.title}</span>
        </Link>
      )}
    </nav>
  );
}
