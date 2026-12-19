import { Code, Note, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("sign-in", "ar");

export default function SignIn() {
  return (
    <DocPage id="sign-in">
      <p>
        تستطيع أي صفحة ويب تزورها إرسال طلبات إلى جهازك أنت. وتسجيل الدخول، مع فحص مصدر كل طلب، يُبعد المواقع الأخرى
        ومستخدمي الجهاز الآخرين عن محادثاتك.
      </p>
      <Section id="sessions" title="البقاء مسجَّل الدخول">
        <p>
          ينتهي تسجيل الدخول بعد 12 ساعة بلا استخدام، أو بعد 30 يومًا في المجموع. وكلاهما من الإعدادات. وبعد خمس
          كلمات مرور خاطئة، يجب أن تنتظر كل محاولة جديدة، مدة أطول في كل مرة.
        </p>
      </Section>
      <Section id="account" title="كلمة المرور وعمليات الدخول">
        <p>
          من <strong lang="en">Settings</strong> ثم <strong lang="en">Account</strong> غيّر اسم المستخدم أو كلمة المرور، وانظر أين سجّلت
          الدخول، وسجّل الخروج من واحد أو من كلها. وتغيير كلمة المرور يُخرجك من كل متصفح آخر.
        </p>
      </Section>
      <Section id="forgot" title="كلمة مرور منسية">
        <p>أعد تعيينها على الجهاز الذي يعمل عليه Tether.ai. يُسجَّل الخروج من كل المتصفحات.</p>
        <CodeBlock code={"tether admin reset-password\ntether admin reset-password --generate\ntether admin show"} lang="shell" />
        <p>
          يطلب الأمر الأول كلمة المرور الجديدة؛ و<Code>--generate</Code> يولّد واحدة ويطبعها.
        </p>
      </Section>
      <Section id="network" title="من جهاز آخر">
        <p>
          يستمع Tether.ai افتراضيًا على <Code>127.0.0.1</Code>. وللوصول إليه من مكان آخر، ضع أمامه وكيلًا عكسيًا
          (reverse proxy) يتولى HTTPS، مثل Caddy أو nginx أو Traefik، وأبقِ Tether.ai على <Code>127.0.0.1</Code> خلفه،
          وأضف الاسم الذي تستخدمه وعنوان الوكيل العكسي إلى <Path>config.toml</Path>:
        </p>
        <CodeBlock code={'[server]\nallowed_hosts = ["tether.home.lan"]\ntrusted_proxies = ["127.0.0.1"]'} lang="toml" />
        <Note>
          الاستماع على <Code>0.0.0.0</Code> بلا وكيل عكسي يعمل، مع تحذير، لكن كلمة مرورك ستعبر الشبكة نصًا مكشوفًا.
        </Note>
      </Section>
    </DocPage>
  );
}
