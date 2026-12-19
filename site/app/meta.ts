import type { MetaDescriptor } from "react-router";
import { MESSAGES } from "./i18n";
import { TRANSLATED, type Locale } from "./i18n/locale";
import { page } from "./site-map";

export const SITE_URL = "https://tether-org-ai.github.io/tether-ai/";

/** The head of a page. A page with an Arabic twin names both languages to the search engines. */
export function pageMeta(id: string, locale: Locale = "en"): MetaDescriptor[] {
  const { path, title, description } = page(id);
  const text = locale === "ar" ? (MESSAGES.ar.meta as Record<string, { title: string; description: string }>)[id] : undefined;
  const name = text?.title ?? title;
  const summary = text?.description ?? description;
  const fullTitle = id === "home" ? "Tether.ai" : `${name} | Tether.ai`;
  const english = `${SITE_URL}${path.slice(1)}`;
  const url = locale === "ar" ? `${SITE_URL}ar${path}` : english;
  const twins: MetaDescriptor[] = TRANSLATED.includes(id)
    ? [
        { tagName: "link", rel: "alternate", hrefLang: "en", href: english },
        { tagName: "link", rel: "alternate", hrefLang: "ar", href: `${SITE_URL}ar${path}` },
        { tagName: "link", rel: "alternate", hrefLang: "x-default", href: english },
      ]
    : [];
  return [
    { title: fullTitle },
    { name: "description", content: summary },
    { tagName: "link", rel: "canonical", href: url },
    ...twins,
    { property: "og:title", content: fullTitle },
    { property: "og:description", content: summary },
    { property: "og:url", content: url },
    { property: "og:locale", content: locale === "ar" ? "ar" : "en" },
    { property: "og:image", content: `${SITE_URL}og.png` },
    { name: "twitter:card", content: "summary_large_image" },
  ];
}
