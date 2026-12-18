// The page of one agent. The same module serves all nine; the address says which.
import { Link, useLocation } from "react-router";
import { AgentLogo } from "../../../components/AgentLogo";
import { Path, Section, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { agents } from "../../../content/agents";
import { pageMeta } from "../../../meta";
import { href } from "../../../site-map";

const slugOf = (pathname: string) => pathname.split("/").filter(Boolean).at(-1)!;

export const meta = ({ location }: { location: { pathname: string } }) => pageMeta(`agent-${slugOf(location.pathname)}`);

const List = ({ items }: { items: string[] }) => (
  <ul>
    {items.map((item) => (
      <li key={item}>{item}</li>
    ))}
  </ul>
);

const Folders = ({ folders }: { folders: string[] }) => (
  <span className="flex flex-col items-start gap-1">
    {folders.map((folder) => (
      <Path key={folder}>{folder}</Path>
    ))}
  </span>
);

export default function AgentPage() {
  const slug = slugOf(useLocation().pathname);
  const agent = agents.find((a) => a.slug === slug)!;
  return (
    <DocPage id={`agent-${agent.slug}`}>
      <p className="flex items-start gap-2.5">
        <span className="mt-0.5 flex shrink-0">
          <AgentLogo id={agent.logo} size={22} />
        </span>
        {agent.about}
      </p>
      <Section id="folders" title="Where its data lives">
        <Table
          label={`${agent.name} folders`}
          head={["System", "Folders"]}
          rows={[
            ["Linux", <Folders key="f" folders={agent.folders.linux} />],
            ["macOS", <Folders key="f" folders={agent.folders.macos} />],
            ["Windows", <Folders key="f" folders={agent.folders.windows} />],
          ]}
        />
      </Section>
      <Section id="reads" title="What Tether.ai reads">
        <List items={agent.reads} />
      </Section>
      <Section id="changes" title="What it can change">
        <List items={agent.changes} />
        <p>
          Every change follows <Link to={href("safe-changes")}>the same safe steps</Link>.
        </p>
      </Section>
      <Section id="never" title="Never opened">
        <List items={agent.neverOpens} />
      </Section>
      <Section id="resume" title="Resume a session">
        {agent.resume ? <CodeBlock code={agent.resume} lang="shell" /> : <p>There is no command: reopen the session in the app.</p>}
      </Section>
      <Section id="limits" title="Good to know">
        <List items={agent.limits} />
      </Section>
    </DocPage>
  );
}
