// Which language a page is in, and where its twin in the other language is. Pure functions, so the build, the head of the
// page and the components all use the same rules.

export type Locale = "en" | "ar";
export const LOCALES: readonly Locale[] = ["en", "ar"];
/** The documentation pages that have an Arabic twin: each is in docs-ar.ts and has its page file under routes/docs-ar/. */
export const DOCS_TRANSLATED: readonly string[] = [
  "docs",
  "install",
  "first-run",
  "tour",
  "faq",
  "find-sessions",
  "read-sessions",
  "move-sessions",
  "prune-and-fork",
  "share-sessions",
  "skills",
  "mcp-servers",
  "accounts",
  "undo",
  "docker",
  "sign-in",
  "agents",
  "agent-claude",
  "agent-codex",
  "agent-cursor",
  "agent-cursor-cli",
  "agent-opencode",
  "agent-antigravity",
  "agent-antigravity-cli",
  "agent-copilot-cli",
  "agent-copilot",
  "safe-changes",
  "one-format",
  "the-index",
  "cli",
  "configuration",
  "data-folder",
  "tether-file",
  "uir",
];
/** The pages that have an Arabic twin under /ar/. Every other page is English only, for now. */
export const TRANSLATED: readonly string[] = ["home", "privacy", ...DOCS_TRANSLATED];
/** The language the visitor last chose, kept in the browser. */
export const LANG_KEY = "tether-lang";

export const dirOf = (locale: Locale): "ltr" | "rtl" => (locale === "ar" ? "rtl" : "ltr");

/** The language of a path. The router path ("/ar/…") and the full path with its base ("/tether-ai/ar/…") both work. */
export function localeOfPath(pathname: string): Locale {
  // Only the first part of the path (after the site base) names the language: "/docs/ar/" is an English page.
  return /^(?:\/tether-ai)?\/ar(?:\/|$)/.test(pathname) ? "ar" : "en";
}

/** The path without its language prefix: "/ar/privacy/" becomes "/privacy/". */
export function englishPath(path: string): string {
  const stripped = path.replace(/^\/ar(?=\/|$)/, "");
  return stripped === "" ? "/" : stripped;
}

/** The path of a page in a language. A page with no Arabic twin keeps its English path. */
export function localizedPath(path: string, pageId: string, locale: Locale): string {
  return locale === "ar" && TRANSLATED.includes(pageId) ? `/ar${path}` : path;
}

/**
 * Where the language button goes from a page: to its twin when there is one, and from an English-only page to the
 * Arabic home page.
 */
export function twinPath(pathname: string, to: Locale, idOfPath: (englishPath: string) => string | undefined): string {
  // The path comes from the address bar, so only a page of the site is ever returned, and never one that begins with a
  // second slash or a backslash, which a link would follow to another site.
  const english = englishPath(pathname.replace(/^\/tether-ai(?=\/)/, ""));
  const id = idOfPath(english);
  if (!id) return to === "ar" ? "/ar/" : "/";
  return to === "ar" && TRANSLATED.includes(id) ? `/ar${english}` : to === "ar" ? "/ar/" : english;
}
