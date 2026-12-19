import { Link } from "react-router";
import { Code, Note, Path, Section, Steps } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("safe-changes", "ar");

export default function SafeChanges() {
  const h = useHref();
  return (
    <DocPage id="safe-changes">
      <p>
        يصعب إعادة بناء ملفات وكلائك. القراءة لا تغيّرها أبدًا، ويمر كل تغيير بالخطوات نفسها.
      </p>
      <Section id="steps" title="الخطوات">
        <Steps>
          <li>
            <strong>الخطة.</strong> يُسرد كل ملف وكل صف في قاعدة بيانات سيمسّه الإجراء، وترى الفرق.
          </li>
          <li>
            <strong>الفحص.</strong> إذا كان الوكيل يستخدم الملف، أو تغيّر الملف منذ الخطة، فلا يحدث شيء.
          </li>
          <li>
            <strong>اللقطة.</strong> يُنسخ كل ملف إلى <Path>~/.tether/snapshots/</Path> مع سجل بمحتوياته.
          </li>
          <li>
            <strong>الكتابة.</strong> يذهب المحتوى الجديد إلى ملف مؤقت يحل بعد ذلك محل الأصل في خطوة واحدة.
          </li>
          <li>
            <strong>التحقق.</strong> تُقرأ النتيجة من جديد. وإن لم تُقرأ كما خُطط لها، يُعاد كل شيء كما كان.
          </li>
          <li>
            <strong>التسجيل.</strong> يظهر التغيير في سجلك، حيث يمكن <Link to={h("undo")}>التراجع</Link> عنه.
          </li>
        </Steps>
        <p>
          ينتهي التغيير بإحدى نهايتين: يتم كاملًا ويُسجَّل، أو يُرجَّع كاملًا. وإذا انقطعت الكهرباء في منتصفه، يعيده
          التشغيل التالي كما كان.
        </p>
      </Section>
      <Section id="versions" title="إصدارات الوكلاء الأحدث">
        <p>
          تتغير صيغ ملفات الوكلاء كثيرًا، لذلك يُعرض كل تغيير في معاينة أولًا وتُحفظ نسخة قبل إجرائه. ويعرض Tether.ai
          إصدار كل وكيل يجده، في التطبيق وفي <Code>tether doctor</Code>. ولا يوقف التغييرات بسبب إصدار أحدث.
        </p>
      </Section>
      <Section id="read-only" title="أوقف التغييرات">
        <Note>
          شغّل <Code>tether serve --read-only</Code> فتتعطل كل التغييرات.
        </Note>
      </Section>
    </DocPage>
  );
}
