import { Link } from "react-router";
import { AgentLogo } from "../../components/AgentLogo";
import { Section, Table } from "../../components/docs/blocks";
import { DocPage } from "../../components/docs/DocPage";
import { agents } from "../../content/agents";
import { pageMeta } from "../../meta";
import { href } from "../../site-map";

export const meta = () => pageMeta("docs");

export default function DocsHome() {
  return (
    <DocPage id="docs">
      <p>
        Tether.ai puts the sessions, skills and MCP servers of your coding agents in one place, on your own machine.
        It reads the files your agents already keep, shows them in your browser, and lets you move and tidy them with
        an undo for every change.
      </p>
      <Section id="start" title="Where to start">
        <ul>
          <li>
            <Link to={href("install")}>Install it</Link> with one command, or with Docker.
          </li>
          <li>
            <Link to={href("first-run")}>Create the admin account</Link> and name your profiles.
          </li>
          <li>
            <Link to={href("tour")}>Take the tour</Link> of the screens.
          </li>
        </ul>
      </Section>
      <Section id="do" title="What you can do">
        <ul>
          <li>
            <Link to={href("find-sessions")}>Find any session</Link> from any agent and any account.
          </li>
          <li>
            <Link to={href("move-sessions")}>Send a session to another agent</Link> and carry on there.
          </li>
          <li>
            <Link to={href("prune-and-fork")}>Cut a long session down</Link> and save it as a fork.
          </li>
          <li>
            <Link to={href("share-sessions")}>Share a session</Link> with a teammate as one file.
          </li>
          <li>
            Compare the <Link to={href("skills")}>skills</Link> and <Link to={href("mcp-servers")}>MCP servers</Link> of
            your agents (beta).
          </li>
        </ul>
      </Section>
      <Section id="agents" title="The agents">
        <p>A command line and a desktop app that keep their sessions in the same place count as one agent.</p>
        <Table
          label="Agents Tether.ai works with"
          head={["Agent", "What it is"]}
          rows={agents.map((agent) => [
            <Link key="name" to={href(`agent-${agent.slug}`)} className="inline-flex items-center gap-2 whitespace-nowrap">
              <AgentLogo id={agent.logo} />
              {agent.name}
            </Link>,
            agent.about,
          ])}
        />
      </Section>
    </DocPage>
  );
}
