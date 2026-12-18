import type { MetaDescriptor } from "react-router";
import { page } from "./site-map";

export const SITE_URL = "https://tether-org-ai.github.io/tether-ai/";

export function pageMeta(id: string): MetaDescriptor[] {
  const { path, title, description } = page(id);
  const fullTitle = id === "home" ? "Tether.ai" : `${title} | Tether.ai`;
  const url = `${SITE_URL}${path.slice(1)}`;
  return [
    { title: fullTitle },
    { name: "description", content: description },
    { tagName: "link", rel: "canonical", href: url },
    { property: "og:title", content: fullTitle },
    { property: "og:description", content: description },
    { property: "og:url", content: url },
    { property: "og:image", content: `${SITE_URL}og.png` },
    { name: "twitter:card", content: "summary_large_image" },
  ];
}
