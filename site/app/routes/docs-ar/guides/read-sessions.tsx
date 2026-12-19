import sessionPrune from "../../../assets/screens/session-prune.webp";
import { Code, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("read-sessions", "ar");

export default function ReadSessions() {
  return (
    <DocPage id="read-sessions">
      <p>افتح محادثة من القائمة أو من نتيجة بحث. تُقرأ محادثات كل وكيل بالطريقة نفسها.</p>
      <Screen
        src={sessionPrune}
        width={1183}
        height={701}
        alt="محادثة مفتوحة في العارض مع تفعيل وضع التقليم: مخرجات أدوات محدَّدة لحذفها، وشريط يعرض الحجم قبل التقليم وبعده، وأمر الاستئناف والتفاصيل على اليمين"
        caption="محادثة كما تقرؤها، مع أمر الاستئناف والتفاصيل على اليمين. هنا وضع التقليم مفعّل: حدّد ما تريد حذفه ويعرض الشريط الحجم قبله وبعده."
      />
      <Section id="conversation" title="المحادثة">
        <p>
          تظهر رسائلك وإجابات الوكيل بالترتيب، منسّقة. واستدعاء الأداة سطر واحد باسم الأداة وملخص قصير؛ افتحه لترى
          مدخلاته ومخرجاته. والتفكير مطويّ وللقراءة فقط. وتظهر الصور حيث أُرسلت.
        </p>
      </Section>
      <Section id="branches" title="الفروع">
        <p>
          عندما يُرجَع في محادثة إلى الوراء أو تُعاد المحاولة، تقرأ أحدث مسار، وتدل علامة على وجود فروع أخرى عند تلك
          النقطة.
        </p>
      </Section>
      <Section id="header" title="ماذا يخبرك الترويس">
        <p>
          العنوان والوكيل والحساب ومجلد المشروع وعدد الرموز (tokens) و، في المحادثة التي أرسلها لك أحد، من شاركها. وإذا
          كان الوكيل لا يسجّل أعداد الرموز، يُعلَّم الرقم بأنه تقديري.
        </p>
      </Section>
      <Section id="resume" title="استأنفها">
        <p>
          يعطيك <strong lang="en">Resume</strong> الأمر الذي يتابع المحادثة في وكيلها، جاهزًا للنسخ، مثل{" "}
          <Code>claude --resume</Code> أو <Code>codex resume</Code>. أما الوكلاء الذين ليس لهم أمر كهذا فتُعاد
          محادثاتهم إلى الفتح من داخل التطبيق.
        </p>
      </Section>
      <Section id="export" title="صدّرها">
        <p>احفظ المحادثة بصيغة Markdown لتقرأها أو تلصقها في مكان آخر، أو بصيغة JSON وهي صيغة Tether.ai الخاصة.</p>
        <CodeBlock code={"tether show 3f9a2c\ntether export 3f9a2c --format md --output session.md"} lang="shell" />
      </Section>
    </DocPage>
  );
}
