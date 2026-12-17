// Every page of the site. Routes, navigation, metadata, previous and next, and internal links all come from here.

export type Section = "site" | "start" | "guides" | "agents" | "concepts" | "reference" | "contributing";

export type PageEntry = {
  id: string;
  path: string;
  file: string;
  title: string;
  description: string;
  section: Section;
  order: number;
};

const SECTIONS: [Section, string][] = [
  ["start", "Getting started"],
  ["guides", "Guides"],
  ["agents", "Agents"],
  ["concepts", "Concepts"],
  ["reference", "Reference"],
  ["contributing", "Contributing"],
];

export const pages: readonly PageEntry[] = [
  {
    id: "home",
    path: "/",
    file: "routes/home.tsx",
    title: "Tether.ai",
    description: "One place on your own machine for the sessions, skills and MCP servers of all your coding agents.",
    section: "site",
    order: 0,
  },
  {
    id: "docs",
    path: "/docs/",
    file: "routes/docs/index.tsx",
    title: "Documentation",
    description: "What Tether.ai is, where to start, and which coding agents it works with.",
    section: "start",
    order: 0,
  },
];

export function page(id: string): PageEntry {
  const found = pages.find((p) => p.id === id);
  if (!found) throw new Error(`No page with id "${id}" in the site map`);
  return found;
}

/** The router path of a page, for `<Link to>`; the router adds the /tether-ai/ base. */
export function href(id: string, hash?: string): string {
  return hash ? `${page(id).path}#${hash}` : page(id).path;
}

export function docsNav(): { section: Section; title: string; pages: PageEntry[] }[] {
  return SECTIONS.map(([section, title]) => ({
    section,
    title,
    pages: pages.filter((p) => p.section === section).sort((a, b) => a.order - b.order),
  })).filter((group) => group.pages.length > 0);
}

export function prevNext(id: string): { prev?: PageEntry; next?: PageEntry } {
  const all = docsNav().flatMap((group) => group.pages);
  const i = all.findIndex((p) => p.id === id);
  return i < 0 ? {} : { prev: all[i - 1], next: all[i + 1] };
}
