import search from "../../../assets/screens/search.webp";
import { Code, Kbd, Section, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("find-sessions", "ar");

export default function FindSessions() {
  return (
    <DocPage id="find-sessions">
      <p>
        تسرد شاشة <strong lang="en">Sessions</strong> كل محادثة من كل وكيل، مع وكيلها وحسابها ومشروعها وعنوانها وأوقاتها وعدد
        رسائلها وحجمها. ويبحث <strong lang="en">Search</strong> داخل الرسائل.
      </p>
      <Screen
        src={search}
        width={1183}
        height={701}
        alt="شاشة البحث: مطابقات مجمّعة حسب المحادثة مع تظليل الكلمات، ومرشِّحات للوكيل والمشروع وقائل الرسالة"
        caption="تُجمَّع المطابقات حسب المحادثة مع تظليل الكلمات. ضيّقها حسب الوكيل أو المشروع أو قائل الرسالة."
      />
      <Section id="filter" title="التصفية والترتيب">
        <p>
          ضيّق القائمة حسب الوكيل والحساب والمشروع والنموذج والتاريخ، أو اعرض المحادثات التي شُورِكت معك فقط. وتبيّن كل
          محادثة أيضًا أين شُغّلت، مثل سطر الأوامر أو تطبيق سطح المكتب أو VS Code، ويمكنك التصفية بذلك كذلك. وتُحفظ
          المرشِّحات في شريط العنوان، فيمكنك حفظ أي عرض في المفضلة.
        </p>
      </Section>
      <Section id="search" title="ابحث في كل رسالة">
        <p>
          اكتب في مربع البحث في الأعلى، أو اضغط <Kbd>Ctrl</Kbd> <Kbd>K</Kbd> (أو <Kbd>⌘</Kbd> <Kbd>K</Kbd> على Mac).
          تُجمَّع النتائج حسب المحادثة مع تظليل الكلمات المطابقة، ويفتح اختيار إحداها المحادثة عند تلك الرسالة.
          وبينما تكتب مرشِّحًا، يقترح المربع قيمه وعدد المحادثات التي تجدها كل قيمة.
        </p>
        <Table
          label="مرشِّحات البحث"
          head={["اكتب", "لتجد"]}
          rows={[
            [<Code key="c">"connection refused"</Code>, "هذه العبارة بحروفها"],
            [<Code key="c">agent:codex</Code>, "محادثات وكيل واحد"],
            [<Code key="c">account:me@example.com</Code>, "محادثات حساب واحد"],
            [<Code key="c">project:billing</Code>, "محادثات في مجلد مشروع"],
            [<Code key="c">after:2026-11-01</Code>, "محادثات منذ تاريخ معيّن"],
            [<Code key="c">role:user</Code>, "الكلمات التي كتبتها أنت؛ وهناك أيضًا role:assistant وrole:tool"],
          ]}
        />
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock code={'tether list --agent claude --since 2026-11-01\ntether search "connection refused"'} lang="shell" />
        <p>
          يمكن اختصار مفتاح المحادثة إلى أي بداية فريدة منه من ستة أحرف فأكثر. وأضف <Code>--json</Code> إلى أي أمر
          للحصول على ناتج يقرؤه سكربت.
        </p>
      </Section>
    </DocPage>
  );
}
