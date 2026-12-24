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
import { useHref, useMessages } from "../i18n";
import { localeOfPath } from "../i18n/locale";
import { LICENSE, REPO } from "../links";
import { pageMeta } from "../meta";

export const meta = ({ location }: { location: { pathname: string } }) => pageMeta("home", localeOfPath(location.pathname));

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

const h2 = "m-0 text-[clamp(40px,5vw,60px)] leading-none";

export default function Home() {
  const m = useMessages();
  const href = useHref();
  const anchors = useRef<HomeAnchors>({
    start: null,
    featuresTop: null,
    notRunning: null,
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
      notRunning: at("notRunning"),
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
          <p data-hero-text className="m-0 text-[19px] leading-[1.6] text-body">
            {m.hero.description}
          </p>
          <div className="flex flex-wrap gap-3">
            <a href="#install" className={primary}>{m.hero.install}</a>
            <Link to={href("docs")} className={secondary}>{m.hero.docs}</Link>
            <a href={REPO} className={`${secondary} inline-flex items-center gap-2`}>
              <GitHubMark size={17} />
              {m.hero.github}
            </a>
          </div>
          <p className="m-0 flex items-center gap-2 text-sm text-quiet">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 3l8 3v6c0 4.5-3.2 7.9-8 9-4.8-1.1-8-4.5-8-9V6z" />
              <path d="M9 12l2 2 4-4" />
            </svg>
            <span>
              {m.hero.license.before}
              <a href={LICENSE} className="text-ink underline underline-offset-2">{m.hero.license.link}</a>
              {m.hero.license.after}
            </span>
          </p>
        </div>
      </div>
      <SessionsScreen startRef={set.start} />
    </section>
      <AgentBand />

      <section id="features" className="mx-auto max-w-[1200px] px-5 pt-28 pb-10 md:px-10">
        <h2 className="sr-only">{m.features}</h2>
        {/* Brings the cord into its gutter above the first station: on a phone it would run through that title. */}
        <div aria-hidden="true" className="cord-row">
          <div className="cord-gutter !min-h-0">
            <div ref={set.featuresTop} className="cord-anchor top-0" />
          </div>
        </div>
        {stations.map((station, i) => (
          <Station key={station.kind} station={station} side={i % 2 === 0 ? "right" : "left"} nodeRef={set.stations[i]} />
        ))}
        {/* The row after six stations is on the right again. */}
        <div className="cord-row" data-side="right">
          <div className="cord-text relative z-2 flex flex-col gap-4 py-10">
            <h2 className="m-0 max-w-[440px] text-[clamp(30px,3.4vw,40px)] leading-[1.05]">{m.notRunning.title}</h2>
            <p className="m-0 max-w-[440px] text-pretty text-lg leading-relaxed text-body">{m.notRunning.body}</p>
            <ul className="m-0 flex max-w-[440px] list-none flex-col gap-1 p-0 font-medium">
              {m.notRunning.points.map((point) => (
                <li key={point}>{point}</li>
              ))}
            </ul>
          </div>
          <div className="cord-gutter">
            <div ref={set.notRunning} aria-hidden="true" className="cord-anchor top-1/2 max-[860px]:top-12" />
          </div>
        </div>
      </section>

      <section id="privacy" ref={set.privacy} aria-labelledby="privacy-title" className="bg-night text-on-night">
        <div className="mx-auto max-w-[1200px] px-5 py-28 md:px-10">
          <div className="cord-row !items-stretch" data-side="right">
            <div className="cord-text relative z-2 flex flex-col justify-center gap-5">
              <h2 id="privacy-title" className={`${h2} max-w-[460px]`}>{m.privacyBand.title}</h2>
              <p className="m-0 max-w-[440px] text-lg leading-relaxed text-night-quiet">
                {m.privacyBand.body}
              </p>
            </div>
            <div className="cord-gutter">
              <div ref={set.privacyTop} aria-hidden="true" className="cord-anchor top-0" />
              <div ref={set.privacyBottom} aria-hidden="true" className="cord-anchor bottom-0" />
            </div>
            <div className="cord-demo relative z-2 flex !flex-col gap-8">
              {m.privacyBand.points.map(([title, body]) => privacyPoint(title, body))}
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto flex max-w-[1200px] flex-col items-center gap-[22px] px-5 pt-40 pb-36 text-center">
        <div ref={set.ring} data-ring aria-hidden="true" className="relative z-2 size-10 rounded-full border-[9px] border-mint bg-surface" />
        <h2 className="relative z-2 m-0 mt-7 text-[clamp(40px,5vw,64px)] leading-none">{m.landing.title}</h2>
        <p className="relative z-2 m-0 max-w-[540px] text-lg leading-relaxed text-body">
          {m.landing.body}
        </p>
        <div className="relative z-2 mt-2 flex flex-wrap justify-center gap-3">
          <Link to={href("docs")} className={primary}>{m.landing.docs}</Link>
          <a href={REPO} className={secondary}>{m.landing.github}</a>
        </div>
      </section>
      <InstallSection />
      <FaqSection />
    </div>
  );
}
