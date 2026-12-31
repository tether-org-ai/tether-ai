import { Link } from "react-router";
import sessionPrune from "../../../assets/screens/session-prune.webp";
import { Code, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("prune-and-fork", "ar");

export default function PruneAndFork() {
  const h = useHref();
  return (
    <DocPage id="prune-and-fork">
      <p>
        تبقى آثار الأخطاء الضخمة أو مخرجات الأدوات الطويلة في سياق المحادثة وتكلّفك رموزًا (tokens) كلما استأنفتها.
        اقتطعها وتابع من نسخة نظيفة.
      </p>
      <Section id="prune" title="قلّم وفرِّع">
        <Steps>
          <li>
            افتح المحادثة واختر <strong lang="en">Prune</strong>.
          </li>
          <li>حدّد الرسائل ومخرجات الأدوات التي تريد حذفها. يعرض شريط تقدير الرموز قبل الحذف وبعده.</li>
          <li>
            اختر <strong lang="en">Save as new session</strong>. النتيجة محادثة جديدة في الوكيل نفسه؛ والأصلية لا تتغير.
          </li>
        </Steps>
        <Screen
          src={sessionPrune}
          width={1183}
          height={701}
          alt="محادثة مفتوحة في العارض مع تفعيل وضع التقليم: مخرجات أدوات محدَّدة لحذفها، وشريط يعرض الحجم قبل التقليم وبعده، وأمر الاستئناف والتفاصيل على اليمين"
          caption="محادثة كما تقرؤها، مع أمر الاستئناف والتفاصيل على اليمين. هنا وضع التقليم مفعّل: حدّد ما تريد حذفه ويعرض الشريط الحجم قبله وبعده."
        />
        <p>يُحفظ استدعاء الأداة ونتيجته أو يُحذفان معًا، فيظل الوكيل قادرًا على قراءة المحادثة.</p>
      </Section>
      <Section id="folder" title="فرِّع إلى مجلد آخر">
        <p>
          إذا نقلت مشروعًا أو استنسخته من جديد، فاختر <strong lang="en">Fork</strong> واكتب المجلد الجديد. عندها تشير المسارات
          في النسخة إليه، وتُستأنف من ذلك المجلد.
        </p>
      </Section>
      <Section id="edit" title="عدّل وأعد التسمية واحذف">
        <p>
          يمكنك تغيير نص رسائلك أنت (وتغيير إجابات الوكيل ممكن أيضًا، مع تحذير)، وإعادة تسمية المحادثة حيث يخزّن الوكيل
          عنوانًا، أو حذفها. وتذهب المحادثة المحذوفة إلى المهملات، حيث يمكنك{" "}
          <Link to={h("undo")}>استعادتها</Link> ما دامت لقطتها محفوظة (انظر الحدود في تلك الصفحة).
        </p>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock code={"tether prune 3f9a2c\ntether fork 3f9a2c\ntether fork 3f9a2c --cwd ~/code/shop\ntether delete 3f9a2c --dry-run"} lang="shell" />
        <p>
          كل أمر يغيّر شيئًا يعرض الخطة ويسأل أولًا. ويتخطى <Code>--yes</Code> السؤال.
        </p>
      </Section>
    </DocPage>
  );
}
