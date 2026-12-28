import { Link } from "react-router";
import sessionsList from "../../assets/screens/sessions-list.webp";
import { Code, Note, Section, Steps } from "../../components/docs/blocks";
import { CodeBlock } from "../../components/docs/CodeBlock";
import { DocPage } from "../../components/docs/DocPage";
import { Screen } from "../../components/docs/Screen";
import { useHref } from "../../i18n";
import { pageMeta } from "../../meta";

export const meta = () => pageMeta("first-run", "ar");

export default function FirstRun() {
  const h = useHref();
  return (
    <DocPage id="first-run">
      <p>لـ Tether.ai حساب واحد هو المدير، وكل صفحة تحتاجه، حتى على جهازك أنت.</p>
      <Section id="admin" title="أنشئ حساب المدير">
        <p>عند أول تشغيل تعرض الطرفية عنوان صفحة الإعداد:</p>
        <CodeBlock
          code={"Tether.ai has no admin account yet. Create it at:\n  http://127.0.0.1:8765/setup"}
        />
        <Steps>
          <li>
            افتح صفحة الإعداد. يفتحها متصفحك عادةً من تلقاء نفسه. ومع Docker افتح <Code>http://127.0.0.1:8765</Code>.
          </li>
          <li>اختر اسم مستخدم (من 3 إلى 32 حرفًا) وكلمة مرور لا تقل عن 12 حرفًا وليست من الكلمات الشائعة.</li>
        </Steps>
        <Note>
          افعل ذلك بعد أول تشغيل مباشرة: ما دام الحساب غير موجود، يستطيع كل من يفتح الصفحة أن ينشئه. وافتراضيًا لا
          يستطيع ذلك إلا حاسوبك.
        </Note>
        <p>بعد تسجيل الدخول تصل إلى شاشة المحادثات، وهي تسرد كل ما وجده Tether.ai على هذا الحاسوب.</p>
        <Screen
          src={sessionsList}
          width={1183}
          height={647}
          alt="شاشة المحادثات: جدول بمحادثات من عدة وكلاء، لكل منها حسابها ومشروعها وحجمها وعمرها"
          caption="كل محادثة من كل وكيل في قائمة واحدة. صفِّها حسب الوكيل أو الحساب أو المشروع أو التاريخ أو النموذج، وافتح أي صف."
        />
      </Section>
      <Section id="unattended" title="من دون صفحة الإعداد">
        <p>
          لـ Docker والسكربتات، اضبط <Code>TETHER_ADMIN_USERNAME</Code> و<Code>TETHER_ADMIN_PASSWORD_FILE</Code>، وهو
          ملف فيه كلمة المرور، مثل سر Docker. يُنشأ المدير عند بدء التشغيل. ولا تُقبل كلمة المرور أبدًا وسيطًا في
          الأمر ولا متغيرًا عاديًا، لأن مستخدمي الجهاز الآخرين يستطيعون قراءتها.
        </p>
      </Section>
      <Section id="profiles" title="اطّلع على ما وجده">
        <p>
          بعد تسجيل الدخول تعرض شاشة الترحيب الوكلاء والحسابات والمحادثات التي وجدها، وأي تحذيرات. والقائمة نفسها متاحة في
          الطرفية:
        </p>
        <CodeBlock code="tether init" lang="shell" />
        <p>
          لكل حساب الاسم الذي يحتفظ به وكيلك له. انظر <Link to={h("accounts")}>الملفات الشخصية والحسابات</Link>.
        </p>
      </Section>
    </DocPage>
  );
}
