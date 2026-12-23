import { DOCS_AR } from "./i18n/docs-ar";
import { en } from "./i18n/en";
import { ar } from "./i18n/ar";
import { englishPath, TRANSLATED, type Locale } from "./i18n/locale";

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
  /** The app flags the screen that the page is about as a beta. */
  beta?: true;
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
  {
    id: "privacy",
    path: "/privacy/",
    file: "routes/privacy.tsx",
    title: "Privacy",
    description: "What Tether.ai reads on your machine, the files it never opens, and what it sends: nothing, unless you ask.",
    section: "site",
    order: 1,
  },
  {
    id: "install",
    path: "/docs/install/",
    file: "routes/docs/install.tsx",
    title: "Install",
    description: "Start Tether.ai with one uvx command, install it with uv or pipx, or run it with Docker Compose.",
    section: "start",
    order: 1,
  },
  {
    id: "first-run",
    path: "/docs/first-run/",
    file: "routes/docs/first-run.tsx",
    title: "First run",
    description: "Create the admin account with the one-time setup code, then name the profiles Tether.ai found.",
    section: "start",
    order: 2,
  },
  {
    id: "tour",
    path: "/docs/tour/",
    file: "routes/docs/tour.tsx",
    title: "A tour of the screens",
    description: "The screens of Tether.ai: sessions, the viewer, search, skills, MCP servers, accounts, history and settings.",
    section: "start",
    order: 3,
  },
  {
    id: "find-sessions",
    path: "/docs/guides/find-sessions/",
    file: "routes/docs/guides/find-sessions.tsx",
    title: "Find sessions",
    description: "Filter the session list and search every message of every coding agent, with exact phrases and filters.",
    section: "guides",
    order: 0,
  },
  {
    id: "read-sessions",
    path: "/docs/guides/read-sessions/",
    file: "routes/docs/guides/read-sessions.tsx",
    title: "Read a session",
    description: "One viewer for every agent: tool calls, thinking, images and branches, with resume and export.",
    section: "guides",
    order: 1,
  },
  {
    id: "move-sessions",
    path: "/docs/guides/move-sessions/",
    file: "routes/docs/guides/move-sessions.tsx",
    title: "Move a session",
    description: "Send a session to another agent or account, in full or as a short handoff, and resume it there.",
    section: "guides",
    order: 2,
  },
  {
    id: "prune-and-fork",
    path: "/docs/guides/prune-and-fork/",
    file: "routes/docs/guides/prune-and-fork.tsx",
    title: "Prune and fork",
    description: "Remove long tool output from a session and save a clean copy, leaving the original as it was.",
    section: "guides",
    order: 3,
  },
  {
    id: "share-sessions",
    path: "/docs/guides/share-sessions/",
    file: "routes/docs/guides/share-sessions.tsx",
    title: "Share a session",
    description: "Hand a session to a teammate as one .tether file, with secrets hidden, and open the ones you receive.",
    section: "guides",
    order: 4,
  },
  {
    id: "skills",
    path: "/docs/guides/skills/",
    file: "routes/docs/guides/skills.tsx",
    title: "Skills",
    description: "See which agent has which skill and spot copies that differ. A read-only beta for now.",
    section: "guides",
    order: 5,
    beta: true,
  },
  {
    id: "mcp-servers",
    path: "/docs/guides/mcp-servers/",
    file: "routes/docs/guides/mcp-servers.tsx",
    title: "MCP servers",
    description: "Compare MCP servers across your agents, with secrets masked. A read-only beta for now.",
    section: "guides",
    order: 6,
    beta: true,
  },
  {
    id: "accounts",
    path: "/docs/guides/accounts/",
    file: "routes/docs/guides/accounts.tsx",
    title: "Profiles and accounts",
    description: "How Tether.ai finds your agent profiles and accounts, and how to give them names.",
    section: "guides",
    order: 7,
  },
  {
    id: "undo",
    path: "/docs/guides/undo/",
    file: "routes/docs/guides/undo.tsx",
    title: "Undo and restore",
    description: "Undo any change Tether.ai made and restore deleted sessions while their snapshots are kept.",
    section: "guides",
    order: 8,
  },
  {
    id: "docker",
    path: "/docs/guides/docker/",
    file: "routes/docs/guides/docker.tsx",
    title: "Run with Docker",
    description: "The sample Compose file explained: mounts, file ownership, paths and allowing changes.",
    section: "guides",
    order: 9,
  },
  {
    id: "sign-in",
    path: "/docs/guides/sign-in/",
    file: "routes/docs/guides/sign-in.tsx",
    title: "Sign-in and network",
    description: "The admin account, how long sign-ins last, a forgotten password, and access from another machine.",
    section: "guides",
    order: 10,
  },
  {
    id: "agents",
    path: "/docs/agents/",
    file: "routes/docs/agents/index.tsx",
    title: "All agents",
    description: "The nine coding agents Tether.ai works with, and the folder where each one keeps its data.",
    section: "agents",
    order: 0,
  },
  {
    id: "agent-claude",
    path: "/docs/agents/claude/",
    file: "routes/docs/agents/agent.tsx",
    title: "Claude",
    description: "Where Claude keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 1,
  },
  {
    id: "agent-codex",
    path: "/docs/agents/codex/",
    file: "routes/docs/agents/agent.tsx",
    title: "Codex",
    description: "Where Codex keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 2,
  },
  {
    id: "agent-cursor",
    path: "/docs/agents/cursor/",
    file: "routes/docs/agents/agent.tsx",
    title: "Cursor",
    description: "Where Cursor keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 3,
  },
  {
    id: "agent-cursor-cli",
    path: "/docs/agents/cursor-cli/",
    file: "routes/docs/agents/agent.tsx",
    title: "Cursor CLI",
    description: "Where Cursor CLI keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 4,
  },
  {
    id: "agent-opencode",
    path: "/docs/agents/opencode/",
    file: "routes/docs/agents/agent.tsx",
    title: "OpenCode",
    description: "Where OpenCode keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 5,
  },
  {
    id: "agent-antigravity",
    path: "/docs/agents/antigravity/",
    file: "routes/docs/agents/agent.tsx",
    title: "Antigravity",
    description: "Where Antigravity keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 6,
  },
  {
    id: "agent-antigravity-cli",
    path: "/docs/agents/antigravity-cli/",
    file: "routes/docs/agents/agent.tsx",
    title: "Antigravity CLI",
    description: "Where Antigravity CLI keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 7,
  },
  {
    id: "agent-copilot-cli",
    path: "/docs/agents/copilot-cli/",
    file: "routes/docs/agents/agent.tsx",
    title: "Copilot CLI",
    description: "Where Copilot CLI keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 8,
  },
  {
    id: "agent-copilot",
    path: "/docs/agents/copilot/",
    file: "routes/docs/agents/agent.tsx",
    title: "Copilot",
    description: "Where Copilot keeps its data, what Tether.ai reads and can change, what it never opens, and how to resume.",
    section: "agents",
    order: 9,
  },
  {
    id: "safe-changes",
    path: "/docs/concepts/safe-changes/",
    file: "routes/docs/concepts/safe-changes.tsx",
    title: "Safe changes",
    description: "How every change is planned, checked, copied, written and read back, so it can always be undone.",
    section: "concepts",
    order: 0,
  },
  {
    id: "one-format",
    path: "/docs/concepts/one-format/",
    file: "routes/docs/concepts/one-format.tsx",
    title: "One format for every agent",
    description: "Why sessions from different agents read, search and transfer the same way in Tether.ai.",
    section: "concepts",
    order: 1,
  },
  {
    id: "the-index",
    path: "/docs/concepts/the-index/",
    file: "routes/docs/concepts/the-index.tsx",
    title: "The index",
    description: "The search index is a cache that follows your files: what a rebuild keeps and what lives elsewhere.",
    section: "concepts",
    order: 2,
  },
  {
    id: "cli",
    path: "/docs/reference/cli/",
    file: "routes/docs/reference/cli.tsx",
    title: "Commands",
    description: "Every tether command: the server, sessions, skills, MCP servers, accounts, history and exit codes.",
    section: "reference",
    order: 0,
  },
  {
    id: "configuration",
    path: "/docs/reference/configuration/",
    file: "routes/docs/reference/configuration.tsx",
    title: "Configuration",
    description: "The config.toml settings file and the environment variables Tether.ai reads, with their defaults.",
    section: "reference",
    order: 1,
  },
  {
    id: "data-folder",
    path: "/docs/reference/data-folder/",
    file: "routes/docs/reference/data-folder.tsx",
    title: "Data folder",
    description: "What Tether.ai keeps in ~/.tether, what is safe to delete and how to back it up.",
    section: "reference",
    order: 2,
  },
  {
    id: "tether-file",
    path: "/docs/reference/tether-file/",
    file: "routes/docs/reference/tether-file.tsx",
    title: "The .tether format",
    description: "What is inside a shared session package: its manifest, the session, images and the checks on opening.",
    section: "reference",
    order: 3,
  },
  {
    id: "uir",
    path: "/docs/reference/uir/",
    file: "routes/docs/reference/uir.tsx",
    title: "The session format",
    description: "The neutral session format behind export and transfer: sessions, messages, blocks and rules.",
    section: "reference",
    order: 4,
  },
  {
    id: "faq",
    path: "/docs/reference/faq/",
    file: "routes/docs/reference/faq.tsx",
    title: "Questions and answers",
    description: "Short answers about privacy, safety, passwords, missing sessions, accounts, Docker and bug reports.",
    section: "reference",
    order: 5,
  },
  {
    id: "contributing",
    path: "/docs/contributing/",
    file: "routes/docs/contributing/index.tsx",
    title: "Contributing",
    description: "Set up the development environment, how changes are made, and where the design records live.",
    section: "contributing",
    order: 0,
  },
  {
    id: "adapters",
    path: "/docs/contributing/adapters/",
    file: "routes/docs/contributing/adapters.tsx",
    title: "Write an adapter",
    description: "Teach Tether.ai another coding agent: the rules, what an adapter provides and the steps to add one.",
    section: "contributing",
    order: 1,
  },
  {
    id: "website",
    path: "/docs/contributing/website/",
    file: "routes/docs/contributing/website.tsx",
    title: "Work on this website",
    description: "Run the website, add a page to its registry, check the build and publish it.",
    section: "contributing",
    order: 2,
  },
];

/** The page file of an Arabic twin: the home and privacy pages show Arabic from their path, a docs page has its own file. */
const arabicFile = (p: PageEntry) => (p.section === "site" ? p.file : p.file.replace("routes/docs/", "routes/docs-ar/"));

/** The title and description of a page in a language, from its own entry or the Arabic catalogs. */
export function textOf(p: PageEntry, locale: Locale): { title: string; description: string } {
  if (locale === "en") return p;
  const site = (ar.meta as Record<string, { title: string; description: string }>)[p.id];
  return DOCS_AR[p.id] ?? site ?? p;
}

/** The Arabic twins of the translated pages, at /ar/…. */
export const arabicPages: readonly PageEntry[] = pages
  .filter((p) => TRANSLATED.includes(p.id))
  .map((p) => ({ ...p, ...textOf(p, "ar"), id: `${p.id}-ar`, path: `/ar${p.path}`, file: arabicFile(p) }));

/** The id of the page at an English router path, if there is one. */
export function idOfPath(path: string): string | undefined {
  return pages.find((p) => p.path === englishPath(path))?.id;
}

export function page(id: string): PageEntry {
  const found = pages.find((p) => p.id === id);
  if (!found) throw new Error(`No page with id "${id}" in the site map`);
  return found;
}

/** The router path of a page, for `<Link to>`; the router adds the /tether-ai/ base. */
export function href(id: string, hash?: string): string {
  return hash ? `${page(id).path}#${hash}` : page(id).path;
}

export type NavPage = { id: string; title: string; to: string; lang: Locale; beta?: true };

/** The sidebar: in Arabic, every page with its Arabic title and address, and the pages still in English as they are. */
export function docsNav(locale: Locale = "en"): { section: Section; title: string; pages: NavPage[] }[] {
  const titles = locale === "ar" ? ar.docs.sections : en.docs.sections;
  return SECTIONS.map(([section]) => ({
    section: section as Exclude<Section, "site">,
    title: titles[section as Exclude<Section, "site">],
    pages: pages
      .filter((p) => p.section === section)
      .sort((a, b) => a.order - b.order)
      .map((p) => {
        const arabic = locale === "ar" && TRANSLATED.includes(p.id);
        return { id: p.id, title: textOf(p, arabic ? "ar" : "en").title, to: arabic ? `/ar${p.path}` : p.path, lang: (arabic ? "ar" : "en") as Locale, beta: p.beta };
      }),
  })).filter((group) => group.pages.length > 0);
}

/** The pages before and after one: in Arabic, only among the pages that have an Arabic twin. */
export function prevNext(id: string, locale: Locale = "en"): { prev?: NavPage; next?: NavPage } {
  const all = docsNav(locale).flatMap((group) => group.pages).filter((p) => locale === "en" || p.lang === "ar");
  const i = all.findIndex((p) => p.id === id);
  return i < 0 ? {} : { prev: all[i - 1], next: all[i + 1] };
}
