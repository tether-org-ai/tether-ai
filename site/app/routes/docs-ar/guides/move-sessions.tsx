import { Link } from "react-router";
import sendReview from "../../../assets/screens/send-review.webp";
import { Code, Note, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("move-sessions", "ar");

export default function MoveSessions() {
  const h = useHref();
  return (
    <DocPage id="move-sessions">
      <p>
        أرسل محادثة إلى وكيل آخر عندما تنفد حصتك أو يناسب المهمة نموذج آخر. وتبقى الأصلية حيث كانت.
      </p>
      <Section id="send" title="أرسل محادثة إلى وكيل آخر">
        <Steps>
          <li>
            افتح المحادثة واختر <strong lang="en">Send to another agent</strong>.
          </li>
          <li>اختر الوكيل المستهدف والملف الشخصي.</li>
          <li>اختر المحادثة كاملة، أو ملخص تسليم قصيرًا (أدناه)، والمجلد الذي ستُستأنف فيه.</li>
          <li>راجع المعاينة: الملفات التي ستُكتب وأي شيء لا يمكن نقله.</li>
          <li>طبّق، ثم انسخ أمر الاستئناف من النتيجة.</li>
        </Steps>
        <Screen
          src={sendReview}
          width={754}
          height={562}
          alt="الخطوة الأخيرة في إرسال محادثة إلى وكيل آخر: ما ينتقل كما هو وما يتحول إلى نص وما يُترك، والملف الذي سيُكتب"
          caption="الخطوة الأخيرة قبل الإرسال: ما ينتقل وما يتغير والملف الذي سيُكتب. لا يحدث شيء حتى تختار Send."
        />
        <p>
          بعض الأشياء تخص مزوّدًا واحدًا، مثل كتل التفكير الموقَّعة، أو لا مقابل لها في الوكيل الآخر. فتُترك أو تتحول
          إلى نص، ويسرد التقرير كلًّا منها.
        </p>
      </Section>
      <Section id="handoff" title="ملخص تسليم قصير بدلًا من ذلك">
        <p>
          لمحادثة طويلة جدًا، أو وكيل مساحته ضيقة، يرسل ملخص التسليم موجزًا: الهدف وآخر الطلبات والملفات التي لُمست
          والأوامر التي نُفّذت وآخر خطأ وأين وصل العمل. ويمكنه أن يبدأ محادثة جديدة أو يكتب <Code>HANDOFF.md</Code> في
          المشروع.
        </p>
        <Note>
          يُبنى الموجز على جهازك افتراضيًا. ويمكنك أن تختار أن يكتبه نموذج، بمزوّدك ومفتاحك أنت؛ عندها يعرض
          Tether.ai ما سيُرسل وإلى أين، ويسألك في كل مرة.
        </Note>
      </Section>
      <Section id="several" title="عدة محادثات معًا">
        <p>
          في شاشة <strong lang="en">Sessions</strong> حدّد حتى 100 محادثة لترسلها أو تسلّمها أو تصدّرها أو تحذفها معًا. وإذا
          تعذّرت إحداها تُنفَّذ البقية، وتُخبَر أيها ولماذا. وتراجع واحد يعيدها كلها.
        </p>
      </Section>
      <Section id="which" title="أي الوكلاء يستقبل محادثة">
        <p>
          يستقبلها Claude Code وCodex وOpenCode وCursor CLI وAntigravity وAntigravity CLI. ويمكن إرسال محادثة من محرر Cursor
          إلى أحدها، ولا يمكن إرسال محادثة إليه. لأجل Cursor اكتب <Code>HANDOFF.md</Code> واطلب من الوكيل أن يقرأه.
        </p>
      </Section>
      <Section id="accounts" title="بين حسابات Claude Desktop">
        <p>
          يأخذ <strong lang="en">Move to account</strong> محادثة من الشريط الجانبي لحساب ويضعها في حساب آخر. أما{" "}
          <strong lang="en">Copy to account</strong> فتجعلها متاحة في الاثنين، نسختين تتابع كل منهما وحدها. وإذا كان الحسابان
          لمنظمتين مختلفتين، ينبّه Tether.ai إلى أن قواعدهما قد لا تسمح بذلك.
        </p>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock
          code={"tether transfer 3f9a2c --to codex --dry-run\ntether transfer 3f9a2c --to codex --cwd ~/code/shop\ntether handoff 3f9a2c --to codex\ntether handoff 3f9a2c --file\ntether accounts move --help"}
          lang="shell"
        />
        <p>
          يعرض <Code>--dry-run</Code> الخطة ولا يغيّر شيئًا. ويمكن <Link to={h("undo")}>التراجع</Link> عن كل تغيير.
        </p>
      </Section>
    </DocPage>
  );
}
