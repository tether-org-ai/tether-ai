import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import lockupDark from "../assets/tether-lockup-on-dark.svg";
import lockup from "../assets/tether-lockup.svg";
import { useHref, useMessages } from "../i18n";
import { RELEASES, REPO } from "../links";
import { formatCount, STARS } from "../stars";
import { GitHubMark } from "./GitHubMark";
import { LanguageToggle } from "./LanguageToggle";
import { ThemeToggle } from "./ThemeToggle";

const link = "text-nav no-underline hover:text-ink";

function StarIcon() {
  return (
    <svg className="hidden min-[400px]:block" width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <path d="M8 .6l2.2 4.7 5.1.7-3.7 3.6.9 5.1L8 12.2l-4.5 2.5.9-5.1L.7 6l5.1-.7z" />
    </svg>
  );
}

export function SiteHeader() {
  const m = useMessages();
  const href = useHref();
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  // Runs once at the start too: a reload or a link to a section opens the page already scrolled.
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 0);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const links = (
    <>
      <Link to={href("home", "features")} onClick={() => setOpen(false)} className={link}>{m.header.features}</Link>
      <Link to={href("home", "install")} onClick={() => setOpen(false)} className={link}>{m.header.install}</Link>
      <Link to={href("privacy")} onClick={() => setOpen(false)} className={link}>{m.header.privacy}</Link>
      <Link to={href("docs")} onClick={() => setOpen(false)} className={link}>{m.header.docs}</Link>
      {/* The top bar is full between 768 and 1023 px, with two buttons beside the GitHub one; the footer and the phone menu have it. */}
      <a href={RELEASES} className={`${link} md:max-lg:hidden`}>{m.header.changelog}</a>
    </>
  );

  return (
    <header data-scrolled={scrolled || undefined} className="site-header sticky top-0 z-20">
      {/* Without JavaScript nothing says that the page has scrolled, so the bar is solid from the start. */}
      <noscript>
        <style>{".site-header{background:var(--c-page)!important}"}</style>
      </noscript>
      <div className="mx-auto flex max-w-[1200px] items-center justify-between gap-3 px-5 py-3 md:px-10 md:py-4">
        <Link to={href("home")} aria-label={m.header.homeLabel} className="flex shrink-0">
          <img src={lockup} alt="" width={124} height={30} className="theme-light h-[22px] w-auto min-[360px]:h-[26px] min-[400px]:h-[30px]" />
          <img src={lockupDark} alt="" width={124} height={30} className="theme-dark h-[22px] w-auto min-[360px]:h-[26px] min-[400px]:h-[30px]" />
        </Link>
        <nav aria-label={m.header.mainNav} className="hidden items-center gap-7 text-[15px] md:flex">{links}</nav>
        <div className="flex items-center gap-1 min-[360px]:gap-1.5 min-[400px]:gap-2">
          <ThemeToggle />
          <LanguageToggle />
          <a
            href={REPO}
            className="flex h-10 items-center gap-2 rounded-[10px] border border-track bg-surface px-2 font-medium min-[360px]:px-2.5 min-[400px]:gap-2.5 min-[400px]:px-3.5 text-ink no-underline"
          >
            <GitHubMark />
            <span className="sr-only sm:not-sr-only">{m.header.github}</span>
            {STARS > 0 && (
              <span className="flex items-center gap-1 border-s border-line ps-2 text-sm text-quiet min-[400px]:ps-2.5">
                <StarIcon />
                <span aria-hidden="true">{formatCount(STARS)}</span>
                <span className="sr-only">{m.header.stars(STARS)}</span>
              </span>
            )}
          </a>
          <button
            ref={button}
            type="button"
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={m.header.menu}
            onClick={() => setOpen(!open)}
            className="flex size-10 items-center justify-center rounded-[10px] border border-track bg-surface text-ink md:hidden"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              {open ? <path d="M6 6l12 12M18 6L6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
            </svg>
          </button>
        </div>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label={m.header.mainNav} className="absolute inset-x-5 top-full flex max-h-[calc(100dvh-var(--header-height)-12px)] flex-col gap-4 overflow-y-auto rounded-2xl border border-line bg-surface p-5 text-base md:hidden">
          {links}
        </nav>
      )}
    </header>
  );
}
