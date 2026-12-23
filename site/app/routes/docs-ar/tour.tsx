import { Link } from "react-router";
import accounts from "../../assets/screens/accounts.webp";
import mcpServers from "../../assets/screens/mcp-servers.webp";
import search from "../../assets/screens/search.webp";
import sessionPrune from "../../assets/screens/session-prune.webp";
import sessionsList from "../../assets/screens/sessions-list.webp";
import skills from "../../assets/screens/skills.webp";
import { Code, Kbd, Section } from "../../components/docs/blocks";
import { DocPage } from "../../components/docs/DocPage";
import { Screen } from "../../components/docs/Screen";
import { useHref } from "../../i18n";
import { pageMeta } from "../../meta";

export const meta = () => pageMeta("tour", "ar");

export default function Tour() {
  const h = useHref();
  return (
    <DocPage id="tour">
      <p>
        شريط داكن على اليسار ينقلك بين الشاشات، ويفتح <Kbd>Ctrl</Kbd> <Kbd>K</Kbd> (أو <Kbd>⌘</Kbd> <Kbd>K</Kbd> على
        Mac) لوحة أوامر من أي مكان. وتستخدم لقطات الشاشة في هذه الصفحة بيانات تجريبية، وواجهة التطبيق بالإنجليزية.
      </p>
      <Section id="sessions" title="المحادثات">
        <p>
          كل محادثة على جهازك، الأحدث أولًا. صفِّها حسب الوكيل والحساب والمشروع والتاريخ والنموذج، أو اعرض ما شُورك
          معك فقط. حدّد عدة محادثات لتنفيذ إجراء عليها معًا، أو أسقط ملف <Code>.tether</Code> في أي مكان لفتحه.
        </p>
        <Screen
          src={sessionsList}
          width={1183}
          height={647}
          alt="شاشة المحادثات: جدول بمحادثات من عدة وكلاء، لكل منها حسابها ومشروعها وحجمها وعمرها"
          caption="كل محادثة من كل وكيل في قائمة واحدة. صفِّها حسب الوكيل أو الحساب أو المشروع أو التاريخ أو النموذج، وافتح أي صف."
        />
      </Section>
      <Section id="viewer" title="محادثة واحدة">
        <p>
          المحادثة، مع طيّ استدعاءات الأدوات والتفكير، وشريط بما يمكنك فعله: الاستئناف والتصدير والمشاركة والتقليم
          والتفريع والإرسال إلى وكيل آخر والحذف. انظر <Link to={h("read-sessions")}>قراءة محادثة</Link>.
        </p>
        <Screen
          src={sessionPrune}
          width={1183}
          height={701}
          alt="محادثة مفتوحة في العارض مع تفعيل وضع التقليم: مخرجات أدوات محدَّدة لحذفها، وشريط يعرض الحجم قبل التقليم وبعده، وأمر الاستئناف والتفاصيل على اليمين"
          caption="محادثة كما تقرؤها، مع أمر الاستئناف والتفاصيل على اليمين. هنا وضع التقليم مفعّل: حدّد ما تريد حذفه ويعرض الشريط الحجم قبله وبعده."
        />
      </Section>
      <Section id="search" title="البحث">
        <p>
          بحث في النص الكامل لكل محادثة، مع تظليل المطابقات وتجميعها حسب المحادثة. انظر{" "}
          <Link to={h("find-sessions")}>البحث عن محادثات</Link>.
        </p>
        <Screen
          src={search}
          width={1183}
          height={701}
          alt="شاشة البحث: مطابقات مجمّعة حسب المحادثة مع تظليل الكلمات، ومرشِّحات للوكيل والمشروع وقائل الرسالة"
          caption="تُجمَّع المطابقات حسب المحادثة مع تظليل الكلمات. ضيّقها حسب الوكيل أو المشروع أو قائل الرسالة."
        />
      </Section>
      <Section id="matrices" beta title="المهارات وخوادم MCP">
        <p>
          شبكة لكل منهما: صف لكل مهارة أو خادم، وعمود لكل ملف إعدادات، فترى ما هو متطابق وما يختلف وما ينقص. انظر{" "}
          <Link to={h("skills")}>المهارات</Link> و<Link to={h("mcp-servers")}>خوادم MCP</Link>.
        </p>
        <Screen
          src={skills}
          width={1440}
          height={810}
          alt="شاشة المهارات بعلامة Beta وللقراءة فقط: صف لكل مهارة وعمود لكل ملف شخصي، يبيّن المثبَّت والمختلف وغير المثبَّت، وملفات المهارة المحدَّدة على اليمين"
          caption="صف لكل مهارة وعمود لكل ملف شخصي. النقطة الممتلئة تعني أنها مثل الباقي، والحلقة تعني أن المحتوى مختلف، والنقطة المتقطعة تعني غير مثبَّتة."
        />
        <Screen
          src={mcpServers}
          width={1440}
          height={810}
          alt="شاشة خوادم MCP بعلامة Beta وللقراءة فقط: صف لكل خادم وعمود لكل وكيل، وإعدادات الخادم المحدَّد على اليمين مع إخفاء سره"
          caption="صف لكل خادم وعمود لكل وكيل. افتح خادمًا لترى إعداداته؛ وتبقى أسراره مخفية حتى تختار Reveal."
        />
      </Section>
      <Section id="accounts" title="الحسابات">
        <p>ملفاتك الشخصية مجمّعة حسب الوكيل، لكل منها اسمه ومجلده وعدد محادثاته.</p>
        <Screen
          src={accounts}
          width={1186}
          height={667}
          alt="شاشة الحسابات: ملفات شخصية مجمّعة حسب الوكيل، لكل منها مجلدها وعدد محادثاتها، ولافتة عن محادثات لا تظهر إلا في حساب آخر"
          caption="ملفات شخصية مجمّعة حسب الوكيل، مع المجلد وعدد المحادثات في كل منها. وتنبّه لافتة إلى محادثات لا تظهر إلا في حساب آخر."
        />
      </Section>
      <Section id="history" title="السجل والمهملات">
        <p>
          كل تغيير أجراه Tether.ai، مع التراجع، والمحادثات التي حذفتها، مع الاستعادة. انظر{" "}
          <Link to={h("undo")}>التراجع والاستعادة</Link>.
        </p>
      </Section>
      <Section id="settings" title="الإعدادات">
        <p>مجلدات الملفات الشخصية، ومدة الاحتفاظ باللقطات، ومزوّد ملخص التسليم، وحسابك وعمليات تسجيل الدخول.</p>
      </Section>
    </DocPage>
  );
}
