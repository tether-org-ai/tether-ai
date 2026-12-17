import { Link } from "react-router";
import { AgentBand } from "../components/AgentBand";
import { SessionsScreen } from "../components/SessionsScreen";
import { REPO } from "../links";
import { pageMeta } from "../meta";
import { href } from "../site-map";

export const meta = () => pageMeta("home");

const primary = "rounded-xl bg-ink px-6 py-[15px] font-medium text-surface no-underline";
const secondary = "rounded-xl border border-track bg-surface px-[23px] py-[14px] font-medium text-ink no-underline";

export default function Home() {
  return (
    <>
      <section className="mx-auto flex max-w-[1200px] flex-col gap-16 px-5 pt-14 pb-28 md:px-10">
      <div className="relative z-2 grid items-end gap-14 min-[861px]:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <h1 className="m-0 text-[clamp(54px,7vw,96px)] leading-[0.95] tracking-[-0.015em]">
          One cord through all your coding agents
        </h1>
        <div className="flex flex-col gap-6 pb-1.5">
          <p className="m-0 text-[19px] leading-[1.6] text-body">
            Tether.ai gathers the sessions, skills and MCP servers of every coding agent you use into one place on your
            own machine. Find any conversation, read it the same way, and carry it to the agent you need next.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to={href("docs")} className={primary}>Read the docs</Link>
            <a href={REPO} className={secondary}>View on GitHub</a>
          </div>
          <p className="m-0 text-sm text-quiet">Open source under the MIT license. Runs on Linux, macOS and Windows.</p>
        </div>
      </div>
      <SessionsScreen />
    </section>
      <AgentBand />
    </>
  );
}
