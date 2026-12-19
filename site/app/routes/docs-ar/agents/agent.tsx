// The page of one agent in Arabic. The same module serves all nine; the address says which.
import { Link, useLocation } from "react-router";
import { AgentLogo } from "../../../components/AgentLogo";
import { Path, Section, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { agents } from "../../../content/agents";
import { agentsAr } from "../../../content/agents-ar";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

const slugOf = (pathname: string) => pathname.split("/").filter(Boolean).at(-1)!;

export const meta = ({ location }: { location: { pathname: string } }) => pageMeta(`agent-${slugOf(location.pathname)}`, "ar");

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
  const h = useHref();
  const slug = slugOf(useLocation().pathname);
  const agent = agents.find((a) => a.slug === slug)!;
  const text = agentsAr[slug]!;
  return (
    <DocPage id={`agent-${agent.slug}`}>
      <p className="flex items-start gap-2.5">
        <span className="mt-0.5 flex shrink-0">
          <AgentLogo id={agent.logo} size={22} />
        </span>
        {text.about}
      </p>
      <Section id="folders" title="أين توجد بياناته">
        <Table
          label={`مجلدات ${agent.name}`}
          head={["النظام", "المجلدات"]}
          rows={[
            ["Linux", <Folders key="f" folders={agent.folders.linux} />],
            ["macOS", <Folders key="f" folders={agent.folders.macos} />],
            ["Windows", <Folders key="f" folders={agent.folders.windows} />],
          ]}
        />
      </Section>
      <Section id="reads" title="ما يقرؤه Tether.ai">
        <List items={text.reads} />
      </Section>
      <Section id="changes" title="ما يمكنه تغييره">
        <List items={text.changes} />
        <p>
          يتبع كل تغيير <Link to={h("safe-changes")}>الخطوات الآمنة نفسها</Link>.
        </p>
      </Section>
      <Section id="never" title="لا يُفتح أبدًا">
        <List items={text.neverOpens} />
      </Section>
      <Section id="resume" title="استأنف محادثة">
        {agent.resume ? <CodeBlock code={agent.resume} lang="shell" /> : <p>لا يوجد أمر: أعد فتح المحادثة في التطبيق.</p>}
      </Section>
      <Section id="limits" title="جيد أن تعرف">
        <List items={text.limits} />
      </Section>
    </DocPage>
  );
}
