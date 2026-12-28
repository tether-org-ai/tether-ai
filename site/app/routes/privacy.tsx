import { Code, Section } from "../components/docs/blocks";
import { useLocale } from "../i18n";
import { localeOfPath } from "../i18n/locale";
import { pageMeta } from "../meta";

export const meta = ({ location }: { location: { pathname: string } }) => pageMeta("privacy", localeOfPath(location.pathname));

export default function Privacy() {
  return useLocale() === "ar" ? <PrivacyAr /> : <PrivacyEn />;
}

function PrivacyEn() {
  return (
    <div className="mx-auto max-w-[1200px] px-5 pt-10 pb-24 md:px-10">
      <article className="doc mx-auto">
        <h1>Privacy</h1>
        <p>
          Tether.ai reads private conversations and settings, so it is built to keep them on your machine. This page says
          what it reads, what it sends and who can open it.
        </p>
        <Section id="reads" title="What it reads">
          <p>
            The session files, skills folders and MCP settings that your coding agents already keep on your computer,
            and, to label accounts, the name and email your agents keep for them.
          </p>
        </Section>
        <Section id="sends" title="What it sends">
          <p>
            Nothing. There is no telemetry, the app loads nothing from the internet, and its logs hold no message text or
            secrets. There is one exception you must turn on: a handoff written by a model sends the session to the
            provider you chose, after showing you the size and destination each time.
          </p>
          <p>
            A package you share goes only where you send it yourself. Tether.ai hides the text you type and nothing else, so
            read the session before you send it.
          </p>
        </Section>
        <Section id="protects" title="Who can open it">
          <p>
            It listens on <Code>127.0.0.1</Code> by default, and every page needs your admin password. The password is stored
            only as a hash, sign-ins only as hashes, and repeated wrong passwords have to wait. Secrets in the
            settings of MCP servers are masked until you reveal them.
          </p>
        </Section>
        <Section id="website" title="This website">
          <p>
            No analytics, no cookies, no fonts or scripts from other sites. It is hosted on GitHub Pages, which keeps its
            own server logs.
          </p>
        </Section>
      </article>
    </div>
  );
}

// The Arabic twin of the page above: the same sections, in the same order, with the same anchors.
function PrivacyAr() {
  return (
    <div className="mx-auto max-w-[1200px] px-5 pt-10 pb-24 md:px-10">
      <article className="doc mx-auto">
        <h1>الخصوصية</h1>
        <p>
          يقرأ Tether.ai محادثات وإعدادات خاصة، ولذلك صُمّم ليبقيها على جهازك. تذكر هذه الصفحة ما يقرؤه،
          وما يرسله، ومن يستطيع فتحه.
        </p>
        <Section id="reads" title="ما الذي يقرؤه">
          <p>
            ملفات المحادثات ومجلدات المهارات وإعدادات MCP التي يحتفظ بها وكلاء البرمجة أصلًا على حاسوبك، وكذلك، لتسمية
            الحسابات، الاسم والبريد اللذان يحتفظ بهما وكلاؤك لها.
          </p>
        </Section>
        <Section id="sends" title="ما الذي يرسله">
          <p>
            لا شيء. لا توجد قياسات عن الاستخدام، ولا يحمّل التطبيق شيئًا من الإنترنت، ولا تحتوي سجلاته نص رسائل ولا أسرارًا.
            وهناك استثناء واحد عليك تفعيله بنفسك: ملخص تسليم يكتبه نموذج، فيُرسل المحادثة إلى المزوّد الذي اخترته، بعد أن
            يعرض عليك الحجم والوجهة في كل مرة.
          </p>
          <p>
            الحزمة التي تشاركها تذهب فقط إلى حيث ترسلها أنت بنفسك. ويُخفي Tether.ai النص الذي تكتبه ولا شيء غيره، فاقرأ
            المحادثة قبل أن ترسلها.
          </p>
        </Section>
        <Section id="protects" title="من يستطيع فتحه">
          <p>
            يستمع افتراضيًا على <Code>127.0.0.1</Code>، وتحتاج كل صفحة إلى كلمة مرور المسؤول. تُخزَّن كلمة المرور على هيئة
            بصمة (hash) فقط، وكذلك عمليات تسجيل الدخول، وتضطر المحاولات الخاطئة المتكررة إلى الانتظار. وتُخفى الأسرار في
            إعدادات خوادم MCP إلى أن تكشفها.
          </p>
        </Section>
        <Section id="website" title="هذا الموقع">
          <p>
            لا تحليلات ولا ملفات تعريف ارتباط ولا خطوط أو سكربتات من مواقع أخرى. يُستضاف على GitHub Pages، الذي يحتفظ
            بسجلات خادمه الخاصة.
          </p>
        </Section>
      </article>
    </div>
  );
}
