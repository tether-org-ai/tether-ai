import { useEffect } from "react";
import { useInRouterContext, useLocation, useNavigate } from "react-router";
import { ar } from "./ar";
import { en } from "./en";
import { LANG_KEY, localeOfPath, localizedPath, TRANSLATED, twinPath, type Locale } from "./locale";
import type { Messages } from "./messages";
import { idOfPath, page } from "../site-map";

export const MESSAGES: Record<Locale, Messages> = { en, ar };

/** The language of the page being shown; English outside a router, as in a unit test of one component. */
export function useLocale(): Locale {
  const inRouter = useInRouterContext();
  // The hook order is the same on every render: a component is always inside a router or always outside one.
  return inRouter ? localeOfPath(useLocation().pathname) : "en";
}

export function useMessages(): Messages {
  return MESSAGES[useLocale()];
}

/** The router path of a page in the language being shown, for `<Link to>`. */
export function useHref(): (id: string, hash?: string) => string {
  const locale = useLocale();
  return (id, hash) => {
    const { path } = page(id);
    const to = localizedPath(path, id, locale);
    return hash ? `${to}#${hash}` : to;
  };
}

/**
 * A visitor who chose Arabic is taken to the Arabic twin when they open an English page that has one. It runs once, when
 * the site is opened, so a link to an English page that the visitor then follows is not turned around again.
 */
export function useRememberedLanguage(): void {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useEffect(() => {
    let chosen: string | null = null;
    try {
      chosen = localStorage.getItem(LANG_KEY);
    } catch {
      // Storage can be blocked: the site then opens in the language of its address.
    }
    const id = idOfPath(pathname);
    if (chosen === "ar" && localeOfPath(pathname) === "en" && id && TRANSLATED.includes(id)) {
      navigate(twinPath(pathname, "ar", idOfPath), { replace: true });
    }
    // Only when the site is opened.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
