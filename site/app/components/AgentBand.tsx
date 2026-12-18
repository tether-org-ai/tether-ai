import { agents } from "../content/agents";
import { AgentLogo } from "./AgentLogo";

function Pills({ hidden }: { hidden?: boolean }) {
  return (
    <ul aria-hidden={hidden} className="m-0 flex list-none p-0">
      {agents.map((agent) => (
        <li
          key={agent.slug}
          className="mr-3.5 flex items-center gap-2.5 rounded-full border border-line bg-surface py-2.5 pr-[18px] pl-3.5 text-[15px] font-medium whitespace-nowrap"
        >
          <AgentLogo id={agent.logo} size={22} />
          {agent.name}
        </li>
      ))}
    </ul>
  );
}

/** The nine agents, scrolling in a loop: the list is drawn twice and moved by half its width. */
export function AgentBand() {
  return (
    <section aria-label="Supported agents" className="band relative z-2 overflow-hidden bg-[#ebeef2] py-[18px]">
      <div className="marquee">
        <Pills />
        <Pills hidden />
      </div>
    </section>
  );
}
