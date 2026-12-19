import { useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { AgentBand } from "../components/AgentBand";
import { FaqSection } from "../components/FaqSection";
import { GitHubMark } from "../components/GitHubMark";
import { InstallSection } from "../components/InstallSection";
import { RotatingTitle } from "../components/RotatingTitle";
import { Cord } from "../components/cord/Cord";
import type { HomeAnchors } from "../components/cord/types";
import { SessionsScreen } from "../components/SessionsScreen";
import { Station } from "../components/Station";
import { stations } from "../content/stations";
import { LICENSE, REPO } from "../links";
import { pageMeta } from "../meta";
import { href } from "../site-map";

export const meta = () => pageMeta("home");

const primary = "rounded-xl bg-ink px-6 py-[15px] font-medium text-surface no-underline";
const secondary = "rounded-xl border border-track bg-surface px-[23px] py-[14px] font-medium text-ink no-underline";

function privacyPoint(title: string, body: string) {
  return (
    <div className="flex flex-col gap-2 border-t border-night-line pt-5">
      <h3 className="m-0 font-sans text-[19px] font-semibold">{title}</h3>
      <p className="m-0 leading-relaxed text-night-quiet">{body}</p>
    </div>
  );
}

const notRunning = [
  ["Works on their own files", "It sits in front of nothing and replaces nothing."],
  ["Every agent in one place", "Search and manage the sessions, skills and MCP servers of all your agents together."],
  ["Safe by default", "Every change is shown first, saved first, and can be undone."],
] as const;

const h2 = "m-0 text-[clamp(40px,5vw,60px)] leading-none";

export default function Home() {
  const anchors = useRef<HomeAnchors>({
    start: null,
    featuresTop: null,
    stations: [],
    privacy: null,
    privacyTop: null,
    privacyBottom: null,
    ring: null,
  });
  const set = useMemo(() => {
    const at = (name: Exclude<keyof HomeAnchors, "stations">) => (element: HTMLElement | null) => {
      anchors.current[name] = element;
    };
    return {
      start: at("start"),
      featuresTop: at("featuresTop"),
      privacy: at("privacy"),
      privacyTop: at("privacyTop"),
      privacyBottom: at("privacyBottom"),
      ring: at("ring"),
      stations: stations.map((_, i) => (element: HTMLElement | null) => {
        anchors.current.stations[i] = element;
      }),
    };
  }, []);

  const root = useRef<HTMLDivElement>(null);
  const [focusIn, setFocusIn] = useState(false);
  return (
    <div ref={root} className="relative">
      <div aria-hidden="true" className="cord-glow" />
      <Cord anchors={anchors} root={root} />
      <section
        onFocus={() => setFocusIn(true)}
        onBlur={() => setFocusIn(false)}
        className="mx-auto flex max-w-[1200px] flex-col gap-16 px-5 pt-14 pb-28 md:px-10"
      >
      <div className="relative z-2 grid items-center gap-14 min-[1400px]:items-end min-[1400px]:pb-5 min-[861px]:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <RotatingTitle paused={focusIn} />
        {/* On wide screens the title sits at the bottom of the row and the text drops by half the height difference, so both are centred on the same line. */}
        <div className="flex flex-col gap-6 min-[1400px]:translate-y-[35px]">
          <p className="m-0 text-[19px] leading-[1.6] text-body">
            Tether.ai puts every coding agent's conversations, skills and MCP servers in one app. Search, share, and move
            them between agents with one click.
          </p>
          <div className="flex flex-wrap gap-3">
            <a href="#install" className={primary}>Install</a>
            <Link to={href("docs")} className={secondary}>Read the docs</Link>
            <a href={REPO} className={`${secondary} inline-flex items-center gap-2`}>
              <GitHubMark size={17} />
              View on GitHub
            </a>
          </div>
          <p className="m-0 flex items-center gap-2 text-sm text-quiet">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 3l8 3v6c0 4.5-3.2 7.9-8 9-4.8-1.1-8-4.5-8-9V6z" />
              <path d="M9 12l2 2 4-4" />
            </svg>
            <span>
              Open source under the <a href={LICENSE} className="text-ink underline underline-offset-2">MIT license</a>.
              Runs on Linux, macOS and Windows.
            </span>
          </p>
        </div>
      </div>
      <SessionsScreen startRef={set.start} />
    </section>
      <AgentBand />

      <section id="features" className="mx-auto max-w-[1200px] px-5 pt-28 pb-10 md:px-10">
        <div className="cord-row" data-side="right">
          <div className="cord-text relative z-2 flex flex-col gap-[18px] py-10">
            <h2 className={`${h2} max-w-[480px]`}>It doesn't run your agents</h2>
            <p className="m-0 max-w-[440px] text-pretty text-lg leading-relaxed text-body">
              Tether.ai isn't another place to launch or chat with agents. It manages what they leave on your computer:
              sessions, skills, MCP servers and accounts. Keep using Claude Code, Codex or Desktop exactly as you do today.
            </p>
            <dl className="m-0 flex max-w-[440px] flex-col gap-4">
              {notRunning.map(([lead, text]) => (
                <div key={lead} className="flex flex-col gap-1 border-t border-line pt-3">
                  <dt className="font-sans text-[17px] font-semibold">{lead}</dt>
                  <dd className="m-0 leading-relaxed text-body">{text}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="cord-gutter">
            <div ref={set.featuresTop} aria-hidden="true" className="cord-anchor top-1/2 max-[860px]:top-12" />
          </div>
        </div>
        {stations.map((station, i) => (
          <Station key={station.kind} station={station} side={i % 2 === 0 ? "right" : "left"} nodeRef={set.stations[i]} />
        ))}
      </section>

      <section id="privacy" ref={set.privacy} aria-labelledby="privacy-title" className="bg-night text-on-night">
        <div className="mx-auto max-w-[1200px] px-5 py-28 md:px-10">
          <div className="cord-row !items-stretch" data-side="right">
            <div className="cord-text relative z-2 flex flex-col justify-center gap-5">
              <h2 id="privacy-title" className={`${h2} max-w-[460px]`}>Nothing leaves your machine</h2>
              <p className="m-0 max-w-[440px] text-lg leading-relaxed text-night-quiet">
                The cord stays on your computer. Tether.ai reads the files your agents already keep and runs on your own
                machine, opening in your browser. The one exception is a handoff you choose to have a model write.
              </p>
            </div>
            <div className="cord-gutter">
              <div ref={set.privacyTop} aria-hidden="true" className="cord-anchor top-0" />
              <div ref={set.privacyBottom} aria-hidden="true" className="cord-anchor bottom-0" />
            </div>
            <div className="cord-demo relative z-2 flex !flex-col gap-8">
              {privacyPoint("No cloud, no tracking", "No account with us and no analytics. Fonts and icons ship inside the app, so it makes no request to any other site.")}
              {privacyPoint("Credentials stay closed", "Login and token files are on a list the app never opens. Secrets in a shared session are masked before the file is written.")}
              {privacyPoint("A snapshot before every change", "Each write is planned, shown to you, saved first and checked after. If anything looks wrong, it rolls back on its own.")}
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto flex max-w-[1200px] flex-col items-center gap-[22px] px-5 pt-40 pb-36 text-center">
        <div ref={set.ring} data-ring aria-hidden="true" className="relative z-2 size-10 rounded-full border-[9px] border-mint bg-surface" />
        <h2 className="relative z-2 m-0 mt-7 text-[clamp(40px,5vw,64px)] leading-none">It lands where you need it</h2>
        <p className="relative z-2 m-0 max-w-[540px] text-lg leading-relaxed text-body">
          Start with the guide, then pick the agents you use. Every feature has its own page, with the exact files it reads
          and writes.
        </p>
        <div className="relative z-2 mt-2 flex flex-wrap justify-center gap-3">
          <Link to={href("docs")} className={primary}>Read the docs</Link>
          <a href={REPO} className={secondary}>View on GitHub</a>
        </div>
      </section>
      <InstallSection />
      <FaqSection />
    </div>
  );
}
