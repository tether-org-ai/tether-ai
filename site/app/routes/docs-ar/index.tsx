import { Link } from "react-router";
import { AgentLogo } from "../../components/AgentLogo";
import { Section, Table } from "../../components/docs/blocks";
import { DocPage } from "../../components/docs/DocPage";
import { agents } from "../../content/agents";
import { agentsAr } from "../../content/agents-ar";
import { useHref } from "../../i18n";
import { pageMeta } from "../../meta";

export const meta = () => pageMeta("docs", "ar");

export default function DocsHome() {
  const h = useHref();
  return (
    <DocPage id="docs">
      <p>
        يجمع Tether.ai محادثات وكلاء البرمجة ومهاراتهم وخوادم MCP في مكان واحد، على جهازك أنت. يقرأ الملفات التي
        يحتفظ بها وكلاؤك أصلًا، ويعرضها في متصفحك، ويتيح لك نقلها وترتيبها مع إمكانية التراجع عن كل تغيير.
      </p>
      <Section id="start" title="من أين تبدأ">
        <ul>
          <li>
            <Link to={h("install")}>ثبّته</Link> بأمر واحد، أو بـ Docker.
          </li>
          <li>
            <Link to={h("first-run")}>أنشئ حساب المدير</Link> وسمِّ ملفاتك الشخصية.
          </li>
          <li>
            <Link to={h("tour")}>خذ جولة</Link> في الشاشات.
          </li>
        </ul>
      </Section>
      <Section id="do" title="ما الذي يمكنك فعله">
        <ul>
          <li>
            <Link to={h("find-sessions")}>اعثر على أي محادثة</Link> من أي وكيل وأي حساب.
          </li>
          <li>
            <Link to={h("move-sessions")}>أرسل محادثة إلى وكيل آخر</Link> وتابع هناك.
          </li>
          <li>
            <Link to={h("prune-and-fork")}>قلّص محادثة طويلة</Link> واحفظها فرعًا جديدًا.
          </li>
          <li>
            <Link to={h("share-sessions")}>شارك محادثة</Link> مع زميل في ملف واحد.
          </li>
          <li>
            أبقِ <Link to={h("skills")}>المهارات</Link> و<Link to={h("mcp-servers")}>خوادم MCP</Link> متطابقة بين
            وكلائك.
          </li>
        </ul>
      </Section>
      <Section id="agents" title="الوكلاء">
        <p>سطر الأوامر وتطبيق سطح المكتب اللذان يحفظان محادثاتهما في المكان نفسه يُعدّان وكيلًا واحدًا.</p>
        <Table
          label="الوكلاء الذين يعمل معهم Tether.ai"
          head={["الوكيل", "ما هو"]}
          rows={agents.map((agent) => [
            <Link key="name" to={h(`agent-${agent.slug}`)} className="inline-flex items-center gap-2 whitespace-nowrap">
              <AgentLogo id={agent.logo} />
              {agent.name}
            </Link>,
            agentsAr[agent.slug]!.about,
          ])}
        />
      </Section>
    </DocPage>
  );
}
