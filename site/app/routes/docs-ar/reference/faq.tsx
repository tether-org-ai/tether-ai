import { Link } from "react-router";
import { Code, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { useHref } from "../../../i18n";
import { REPO } from "../../../links";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("faq", "ar");

export default function Faq() {
  const h = useHref();
  return (
    <DocPage id="faq">
      <Section id="leaves" title="هل يغادر شيء جهازي؟">
        <p>
          لا. يقرأ Tether.ai ملفات موجودة أصلًا، ولا يجمع أي قياسات، ولا يحمّل شيئًا من الإنترنت، ويُبعد نص الرسائل
          والأسرار عن سجلاته. وحده ملخص التسليم الذي يكتبه نموذج يرسل محادثة إلى مكان ما، وهو يسألك أولًا. انظر{" "}
          <Link to={h("privacy")}>الخصوصية</Link>.
        </p>
      </Section>
      <Section id="t3" title="هل Tether.ai مثل T3 Code؟">
        <p>
          لا. T3 Code واجهة أمامية لتشغيل الوكلاء. أما Tether.ai فلا يشغّل الوكلاء. يدير المحادثات والمهارات وخوادم MCP
          والحسابات التي يتركونها على جهازك، ويعمل على ملفات الوكلاء نفسها، فتواصل استخدام Claude Code وCodex وDesktop
          كما تفعل اليوم. وهما يؤديان عملين مختلفين ويمكن استخدامهما معًا.
        </p>
      </Section>
      <Section id="break" title="هل يمكن أن يُتلف ملفات وكلائي؟">
        <p>
          يُفحص كل تغيير، وتُنسخ الملفات قبله، ثم يُقرأ من جديد، ويمكن التراجع عنه. انظر{" "}
          <Link to={h("safe-changes")}>التغييرات الآمنة</Link>.
        </p>
      </Section>
      <Section id="password" title="لماذا كلمة مرور على جهازي أنا؟">
        <p>
          لأن أي صفحة ويب تزورها تستطيع إرسال طلبات إلى <Code>127.0.0.1</Code>. انظر{" "}
          <Link to={h("sign-in")}>تسجيل الدخول</Link>.
        </p>
      </Section>
      <Section id="missing" title="محادثاتي لا تظهر">
        <p>تحقق مما وجده Tether.ai:</p>
        <CodeBlock code={"tether doctor\ntether list --agent claude"} lang="shell" />
        <p>
          يسرد <Code>doctor</Code> الملفات الشخصية التي وجدها وأين بحث. ومجلدات كل وكيل في{" "}
          <Link to={h("agents")}>صفحات الوكلاء</Link>. وأضف أي مجلد غير معتاد من الإعدادات.
        </p>
      </Section>
      <Section id="terminal-count" title="لماذا يسرد Claude Code في الطرفية محادثات أكثر؟">
        <p>
          لا توجد محادثة مفقودة. قائمة Claude Code في الطرفية تعرض كل ملف محادثة محفوظ لمجلد ما. أما Tether.ai فيعرض
          محادثاتك النشطة، كما يفعل Claude Desktop، ولذلك يترك نوعين من الملفات:
        </p>
        <ul>
          <li>
            <strong>المحادثات المؤرشفة.</strong> أرشفة محادثة في Claude Desktop تخفيها هناك، لكن ملفها يبقى على القرص
            وتظل الطرفية تسرده.
          </li>
          <li>
            <strong>الأجزاء الأقدم من محادثة.</strong> يتابع Claude Desktop المحادثة أحيانًا في ملف جديد. يعرض Tether.ai
            محادثة واحدة بأحدث أجزائها، أما الطرفية فتسرد كل ملف، فقد يظهر العنوان نفسه أكثر من مرة.
          </li>
        </ul>
        <p>ما زال البحث يجد المحادثات المؤرشفة. ولسردها أيضًا:</p>
        <CodeBlock code="tether list --archived --all" lang="shell" />
      </Section>
      <Section id="damaged" title="يقول التنبيه إن قاعدة البيانات تالفة">
        <p>
          التالف هو فهرس البحث، أما محادثات وكلائك فسليمة. يبني Tether.ai الفهرس من جديد بنفسه. فإن بقي التنبيه، اختر فيه{" "}
          <strong lang="en">Rebuild the index</strong>، أو أوقف Tether.ai ونفّذ:
        </p>
        <CodeBlock code="tether index rebuild" lang="shell" />
        <p>
          يبقى حساب المدير وسجل تغييراتك محفوظين. ولا تفيد إعادة تثبيت Tether.ai، لأن الفهرس في <Path>~/.tether</Path>،
          وهو مجلد يبقى.
        </p>
        <p>
          قد يسبّب ذلك تشغيل نسختين على مجلد البيانات نفسه، مثل نسخة من <Code>uvx</Code> وأخرى في Docker. شغّل واحدة في كل
          مرة، أو أعطِ كل نسخة مجلدها بـ <Code>TETHER_HOME</Code>.
        </p>
      </Section>
      <Section id="account" title="محادثة تظهر بحساب خاطئ">
        <p>
          انظر <Link to={h("accounts", "wrong")}>الملفات الشخصية والحسابات</Link>.
        </p>
      </Section>
      <Section id="docker-paths" title="Docker يعرض مسارات مثل /host-home">
        <p>
          أضف <Code>TETHER_HOME_MAP</Code>، كما في <Link to={h("docker", "paths")}>ملف Compose النموذجي</Link>.
        </p>
      </Section>
      <Section id="bug" title="كيف أبلّغ عن خطأ؟">
        <p>
          افتح <a href={`${REPO}/issues`}>بلاغًا على GitHub</a> مع ناتج <Code>tether doctor</Code>. ويجمع{" "}
          <Code>tether doctor --bundle</Code> السجلات والإعدادات من دون أي محتوى من المحادثات. وأبلغ عن أي مشكلة أمنية
          على نحو خاص، كما تشرح <a href={`${REPO}/blob/main/SECURITY.md`}>سياسة الأمان</a>.
        </p>
      </Section>
    </DocPage>
  );
}
