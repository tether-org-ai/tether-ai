import { Link } from "react-router";
import lockupDark from "../assets/tether-lockup-on-dark.svg";
import lockup from "../assets/tether-lockup.svg";
import { LICENSE, RELEASES, REPO, SECURITY } from "../links";
import { href } from "../site-map";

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
  return (
    <footer className="relative z-2 border-t border-line bg-surface">
      <div className="mx-auto flex max-w-[1200px] flex-col gap-10 px-5 py-14 md:px-10">
        <div className="flex flex-wrap justify-between gap-10">
          <div className="flex max-w-xs flex-col gap-3.5">
            <img src={lockup} alt="Tether.ai" width={116} height={28} className="theme-light h-7 w-auto self-start" />
            <img src={lockupDark} alt="Tether.ai" width={116} height={28} className="theme-dark h-7 w-auto self-start" />
            <p className="m-0 text-sm leading-relaxed text-quiet">
              One place for your coding agents' sessions, skills and MCP servers, on your own machine.
            </p>
          </div>
          <div className="grid grid-cols-2 gap-x-10 gap-y-8 text-sm sm:grid-cols-3 sm:gap-12">
            <Column title="Product">
              <Link to={href("home", "features")} className={link}>Features</Link>
              <Link to={href("home", "install")} className={link}>Install</Link>
              <Link to={href("privacy")} className={link}>Privacy</Link>
              <a href={RELEASES} className={link}>Changelog</a>
            </Column>
            <Column title="Docs">
              <Link to={href("install")} className={link}>Getting started</Link>
              <Link to={href("find-sessions")} className={link}>Guides</Link>
              <Link to={href("cli")} className={link}>Reference</Link>
            </Column>
            <Column title="Project">
              <a href={REPO} className={link}>GitHub</a>
              <Link to={href("contributing")} className={link}>Contributing</Link>
              <a href={SECURITY} className={link}>Security</a>
              <a href={LICENSE} className={link}>MIT license</a>
            </Column>
          </div>
        </div>
        <p className="m-0 border-t border-line pt-6 text-[13px] leading-relaxed text-quiet">
          Tether.ai is an independent project, not affiliated with or endorsed by Anthropic, OpenAI, Anysphere, Google,
          GitHub, Microsoft or the OpenCode project. Their names and logos identify the agents Tether.ai works with. The sparkle icon in the home page title is by emiliolonardo_design, from the Noun Project.
        </p>
      </div>
    </footer>
  );
}
