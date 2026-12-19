import { Link } from "react-router";
import { AgentLogo } from "../../../components/AgentLogo";
import { Path, Section, Table } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { agents } from "../../../content/agents";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("agents", "ar");

export default function Agents() {
  const h = useHref();
  return (
    <DocPage id="agents">
      <p>
        يعمل Tether.ai مع تسعة وكلاء. وتذكر كل صفحة أين يحتفظ ذلك الوكيل ببياناته، وما يُقرأ وما يمكن تغييره، وما لا
        يُفتح أبدًا.
      </p>
      <Section id="list" title="أين يحتفظ كل منهم ببياناته">
        <Table
          label="الوكلاء ومجلداتهم على Linux"
          head={["الوكيل", "المجلدات على Linux"]}
          rows={agents.map((agent) => [
            <Link key="name" to={h(`agent-${agent.slug}`)} className="inline-flex items-center gap-2 whitespace-nowrap">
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
      <Section id="one-or-two" title="وكيل واحد أم اثنان">
        <p>
          عندما يحتفظ سطر أوامر وتطبيق سطح مكتب بالمحادثات في المكان نفسه، فهما وكيل واحد، وتُعلَّم كل محادثة بالمكان
          الذي شُغّلت فيه. وهكذا Claude وCodex وOpenCode وCopilot CLI. أما Cursor وCursor CLI، وAntigravity وAntigravity
          CLI، فتحتفظ بمحادثاتها منفصلة، لذلك تُسرد كلٌّ على حدة.
        </p>
      </Section>
    </DocPage>
  );
}
