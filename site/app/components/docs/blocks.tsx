// The building blocks docs pages are written with.
import { Children, isValidElement } from "react";
import { useMessages } from "../../i18n";
import { BetaBadge } from "../BetaBadge";

export type SectionEntry = { id: string; title: string; level: 2 | 3 };

type SectionProps = { id: string; title: string; level?: 2 | 3; beta?: boolean; children?: React.ReactNode };

export function Section({ id, title, level = 2, beta, children }: SectionProps) {
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <section>
      <Heading id={id}>
        <a href={`#${id}`} className="anchor">
          {title}
        </a>
        {beta && <> <BetaBadge /></>}
      </Heading>
      {children}
    </section>
  );
}

/** The sections among a page's JSX children, for "On this page": the page never lists its headings twice. */
export function collectSections(children: React.ReactNode): SectionEntry[] {
  return Children.toArray(children).flatMap((child) => {
    if (!isValidElement<{ children?: React.ReactNode }>(child)) return [];
    const inner = collectSections(child.props.children);
    if (child.type !== Section) return inner;
    const { id, title, level = 2 } = child.props as SectionProps;
    return [{ id, title, level }, ...inner];
  });
}

export const Code = ({ children }: { children: React.ReactNode }) => <code dir="ltr">{children}</code>;

export const Kbd = ({ children }: { children: React.ReactNode }) => <kbd dir="ltr">{children}</kbd>;

export const Path = ({ children }: { children: React.ReactNode }) => <code dir="ltr" className="path">{children}</code>;

/** Numbered steps, only where the order matters. */
export const Steps = ({ children }: { children: React.ReactNode }) => <ol>{children}</ol>;

/** For something the reader must not miss. Used sparingly. */
export function Note({ children }: { children: React.ReactNode }) {
  const m = useMessages().docs;
  return (
    <aside aria-label={m.note} className="rounded-xl border border-line border-s-4 border-s-blue bg-surface px-4 py-3">
      {children}
    </aside>
  );
}

type TableProps = { label: string; head: React.ReactNode[]; rows: React.ReactNode[][] };

export function Table({ label, head, rows }: TableProps) {
  const m = useMessages().docs;
  // Focusable, so a wide table can be scrolled with the keyboard.
  return (
    <div role="region" aria-label={m.scrollable(label)} tabIndex={0} className="overflow-x-auto">
      <table aria-label={label}>
        <thead>
          <tr>
            {head.map((cell, i) => (
              <th key={i} scope="col">
                {cell}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td key={j}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
