import { Link } from "react-router";
import lockup from "../assets/tether-lockup.svg";
import { RELEASES, REPO } from "../links";
import { href } from "../site-map";

const link = "text-[#3a4556] no-underline hover:text-ink";

export function SiteHeader() {
  return (
    <header className="relative z-2 mx-auto flex w-full max-w-[1200px] flex-wrap items-center justify-between gap-4 px-5 py-6 md:px-10">
      <Link to={href("home")} aria-label="Tether.ai home" className="flex">
        <img src={lockup} alt="" width={124} height={30} className="h-[30px] w-auto" />
      </Link>
      <nav aria-label="Main" className="flex flex-wrap items-center gap-x-7 gap-y-2 text-[15px]">
        <Link to={href("home", "features")} className={link}>Features</Link>
        <Link to={href("home", "privacy")} className={link}>Privacy</Link>
        <Link to={href("docs")} className={link}>Docs</Link>
        <a href={RELEASES} className={link}>Changelog</a>
        <a href={REPO} className="rounded-[10px] border border-track bg-surface px-4 py-2 font-medium text-ink no-underline">
          GitHub
        </a>
      </nav>
    </header>
  );
}
