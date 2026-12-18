import { Link } from "react-router";
import { href, prevNext } from "../../site-map";

export function PrevNext({ id }: { id: string }) {
  const { prev, next } = prevNext(id);
  if (!prev && !next) return null;
  const box = "flex flex-col rounded-xl border border-line bg-surface px-4 py-3 !text-ink !no-underline hover:border-track";
  return (
    <nav aria-label="Previous and next" className="mt-14 grid gap-3 sm:grid-cols-2">
      {prev ? (
        <Link to={href(prev.id)} className={box}>
          <span className="text-sm text-quiet">Previous: </span>
          <span className="font-semibold">{prev.title}</span>
        </Link>
      ) : (
        <span />
      )}
      {next && (
        <Link to={href(next.id)} className={`${box} sm:items-end`}>
          <span className="text-sm text-quiet">Next: </span>
          <span className="font-semibold">{next.title}</span>
        </Link>
      )}
    </nav>
  );
}
