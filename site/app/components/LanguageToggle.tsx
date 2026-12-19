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
      className="flex h-10 min-w-10 items-center justify-center rounded-[10px] border border-track bg-surface px-2.5 text-[15px] font-medium text-ink no-underline sm:px-3.5"
    >
      {/* On a phone the header has room for an icon only; the name is the language, as it is beside the word on a wider screen. */}
      <svg className="sm:hidden" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18" />
      </svg>
      <span className="hidden sm:inline">{m.language.other}</span>
    </Link>
  );
}
