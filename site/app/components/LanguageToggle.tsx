import { Link, useLocation } from "react-router";
import { useMessages } from "../i18n";
import { LANG_KEY, twinPath } from "../i18n/locale";
import { idOfPath } from "../site-map";

/**
 * The language button. It is a link to the same page in the other language (or to the Arabic home page from a page with no
 * Arabic twin), named in that language, and it remembers the choice for the next visit.
 */
export function LanguageToggle() {
  const m = useMessages();
  const { pathname } = useLocation();
  const target = m.language.otherLang;
  const remember = () => {
    try {
      localStorage.setItem(LANG_KEY, target);
    } catch {
      // Storage can be blocked; the choice then lasts until the page is closed.
    }
  };
  return (
    <Link
      to={twinPath(pathname, target, idOfPath)}
      lang={target}
      hrefLang={target}
      aria-label={m.language.other}
      onClick={remember}
      title={m.language.other}
      className="flex size-10 items-center justify-center rounded-[10px] border border-track bg-surface text-ink no-underline"
    >
      {/* An icon, like the theme button beside it; the name of the other language is its label and its tooltip. */}
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18" />
      </svg>
    </Link>
  );
}
