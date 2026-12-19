import { agents } from "../content/agents";
import { useMessages } from "../i18n";
import { AgentLogo } from "./AgentLogo";

function Items({ hidden }: { hidden?: boolean }) {
  return (
    <ul aria-hidden={hidden} className="m-0 flex list-none p-0">
      {agents.map((agent) => (
        <li key={agent.slug} className="me-12 flex items-center gap-3 text-[17px] font-medium whitespace-nowrap">
          <AgentLogo id={agent.logo} size={28} />
          {agent.name}
        </li>
      ))}
    </ul>
  );
}

/** The agents' logos and names, moving right to left in a loop: the list is drawn twice and moved by half its width. */
export function AgentBand() {
  const m = useMessages();
  return (
    <section aria-labelledby="band-title" className="band relative z-2 py-12">
      <p
        id="band-title"
        data-on-cord
        className="relative z-2 mx-auto mb-7 w-fit max-w-[calc(100%-40px)] rounded-full border border-line bg-surface px-5 py-2 text-center text-[15px] text-quiet"
      >
        {m.band}
      </p>
      {/* The logos move the same way in every language. */}
      <div dir="ltr" className="marquee-mask overflow-hidden">
        <div className="marquee">
          <Items />
          <Items hidden />
        </div>
      </div>
    </section>
  );
}
