import { Link } from "react-router";
import { AgentLogo } from "../../../components/AgentLogo";
import { Path, Section, Table } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { agents } from "../../../content/agents";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

export const meta = () => pageMeta("agents");

export default function Agents() {
  return (
    <DocPage id="agents">
      <p>
        Tether.ai works with nine agents. Each page says where that agent keeps its data, what is read and can be
        changed, and what is never opened.
      </p>
      <Section id="list" title="Where each one keeps its data">
        <Table
          label="Agents and their folders on Linux"
          head={["Agent", "Folders on Linux"]}
          rows={agents.map((agent) => [
            <Link key="name" to={href(`agent-${agent.slug}`)} className="inline-flex items-center gap-2 whitespace-nowrap">
              <AgentLogo id={agent.logo} />
              {agent.name}
            </Link>,
            <span key="folders" className="flex flex-col items-start gap-1">
              {agent.folders.linux.map((folder) => (
                <Path key={folder}>{folder}</Path>
              ))}
            </span>,
          ])}
        />
      </Section>
      <Section id="one-or-two" title="One agent or two">
        <p>
          When a command line and a desktop app keep sessions in the same place, they are one agent, and each session is
          labelled with where it ran. Claude, Codex, OpenCode and Copilot CLI are like that. Cursor and Cursor CLI, and
          Antigravity and Antigravity CLI, keep sessions apart, so they are listed separately.
        </p>
      </Section>
    </DocPage>
  );
}
