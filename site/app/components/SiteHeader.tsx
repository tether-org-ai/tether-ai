import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import lockupDark from "../assets/tether-lockup-on-dark.svg";
import lockup from "../assets/tether-lockup.svg";
import { RELEASES, REPO } from "../links";
import { href } from "../site-map";
import { formatCount, STARS } from "../stars";
import { GitHubMark } from "./GitHubMark";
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
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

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
      <Link to={href("home", "features")} onClick={() => setOpen(false)} className={link}>Features</Link>
      <Link to={href("home", "install")} onClick={() => setOpen(false)} className={link}>Install</Link>
      <Link to={href("privacy")} onClick={() => setOpen(false)} className={link}>Privacy</Link>
      <Link to={href("docs")} onClick={() => setOpen(false)} className={link}>Docs</Link>
      <a href={RELEASES} className={link}>Changelog</a>
    </>
  );

  return (
    <header className="relative z-20 mx-auto w-full max-w-[1200px] px-5 py-5 md:px-10 md:py-6">
      <div className="flex items-center justify-between gap-3">
        <Link to={href("home")} aria-label="Tether.ai home" className="flex shrink-0">
          <img src={lockup} alt="" width={124} height={30} className="theme-light h-[26px] w-auto min-[400px]:h-[30px]" />
          <img src={lockupDark} alt="" width={124} height={30} className="theme-dark h-[26px] w-auto min-[400px]:h-[30px]" />
        </Link>
        <nav aria-label="Main" className="hidden items-center gap-7 text-[15px] md:flex">{links}</nav>
        <div className="flex items-center gap-1.5 min-[400px]:gap-2">
          <ThemeToggle />
          <a
            href={REPO}
            className="flex h-10 items-center gap-2 rounded-[10px] border border-track bg-surface px-2.5 font-medium min-[400px]:gap-2.5 min-[400px]:px-3.5 text-ink no-underline"
          >
            <GitHubMark />
            <span className="sr-only sm:not-sr-only">GitHub</span>
            {STARS > 0 && (
              <span className="flex items-center gap-1 border-l border-line pl-2 text-sm text-quiet min-[400px]:pl-2.5">
                <StarIcon />
                <span aria-hidden="true">{formatCount(STARS)}</span>
                <span className="sr-only">{STARS === 1 ? "1 star" : `${STARS} stars`}</span>
              </span>
            )}
          </a>
          <button
            ref={button}
            type="button"
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label="Menu"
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
        <nav id="mobile-nav" aria-label="Main" className="mt-3 flex flex-col gap-4 rounded-2xl border border-line bg-surface p-5 text-base md:hidden">
          {links}
        </nav>
      )}
    </header>
  );
}
