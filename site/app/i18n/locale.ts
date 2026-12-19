// Which language a page is in, and where its twin in the other language is. Pure functions, so the build, the head of the
// page and the components all use the same rules.

export type Locale = "en" | "ar";
export const LOCALES: readonly Locale[] = ["en", "ar"];
/** The pages that have an Arabic twin under /ar/. Every other page is English only, for now. */
export const TRANSLATED: readonly string[] = ["home", "privacy"];
/** The language the visitor last chose, kept in the browser. */
export const LANG_KEY = "tether-lang";

export const dirOf = (locale: Locale): "ltr" | "rtl" => (locale === "ar" ? "rtl" : "ltr");

/** The language of a path. The router path ("/ar/…") and the full path with its base ("/tether-ai/ar/…") both work. */
export function localeOfPath(pathname: string): Locale {
  return /(^|\/)ar(\/|$)/.test(pathname) ? "ar" : "en";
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
  const english = englishPath(pathname.replace(/^\/tether-ai(?=\/)/, ""));
  if (to === "en") return english;
  const id = idOfPath(english);
  return id && TRANSLATED.includes(id) ? `/ar${english}` : "/ar/";
}
