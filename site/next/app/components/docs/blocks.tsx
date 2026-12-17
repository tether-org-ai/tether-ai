// The building blocks docs pages are written with.
import { Children, isValidElement } from "react";

export type SectionEntry = { id: string; title: string; level: 2 | 3 };

type SectionProps = { id: string; title: string; level?: 2 | 3; children?: React.ReactNode };

export function Section({ id, title, level = 2, children }: SectionProps) {
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <section aria-labelledby={id}>
      <Heading id={id} className="scroll-mt-6">
        <a href={`#${id}`} className="anchor">
          {title}
        </a>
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
