import { Link } from "react-router";
import lockupDark from "../assets/tether-lockup-on-dark.svg";
import lockup from "../assets/tether-lockup.svg";
import { useHref, useMessages } from "../i18n";
import { LICENSE, RELEASES, REPO, SECURITY } from "../links";

const link = "text-nav no-underline hover:text-ink";

function Column({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-2.5">
      <p className="m-0 font-semibold">{title}</p>
      {children}
    </div>
  );
}

export function SiteFooter() {
  const m = useMessages();
  const href = useHref();
  return (
    <footer className="relative z-2 border-t border-line bg-surface">
      <div className="mx-auto flex max-w-[1200px] flex-col gap-10 px-5 py-14 md:px-10">
        <div className="flex flex-wrap justify-between gap-10">
          <div className="flex max-w-xs flex-col gap-3.5">
            <img src={lockup} alt="Tether.ai" width={116} height={28} className="theme-light h-7 w-auto self-start" />
            <img src={lockupDark} alt="Tether.ai" width={116} height={28} className="theme-dark h-7 w-auto self-start" />
            <p className="m-0 text-sm leading-relaxed text-quiet">{m.footer.tagline}</p>
          </div>
          <div className="grid grid-cols-2 gap-x-10 gap-y-8 text-sm sm:grid-cols-3 sm:gap-12">
            <Column title={m.footer.product}>
              <Link to={href("home", "features")} className={link}>{m.header.features}</Link>
              <Link to={href("home", "install")} className={link}>{m.header.install}</Link>
              <Link to={href("privacy")} className={link}>{m.header.privacy}</Link>
              <a href={RELEASES} className={link}>{m.header.changelog}</a>
            </Column>
            <Column title={m.footer.docs}>
              <Link to={href("install")} className={link}>{m.footer.gettingStarted}</Link>
              <Link to={href("find-sessions")} className={link}>{m.footer.guides}</Link>
              <Link to={href("cli")} className={link}>{m.footer.reference}</Link>
            </Column>
            <Column title={m.footer.project}>
              <a href={REPO} className={link}>{m.header.github}</a>
              <Link to={href("contributing")} className={link}>{m.footer.contributing}</Link>
              <a href={SECURITY} className={link}>{m.footer.security}</a>
              <a href={LICENSE} className={link}>{m.footer.license}</a>
            </Column>
          </div>
        </div>
        <p className="m-0 border-t border-line pt-6 text-[13px] leading-relaxed text-quiet">
          {m.footer.disclaimer}
        </p>
      </div>
    </footer>
  );
}
