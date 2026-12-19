import { Link } from "react-router";
import { Section } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("one-format", "ar");

export default function OneFormat() {
  const h = useHref();
  return (
    <DocPage id="one-format">
      <p>
        يخزّن كل وكيل المحادثات بطريقته. ويقرأ Tether.ai كلًّا منها في صيغة محايدة واحدة، فيعمل عارض واحد وبحث واحد
        ونقل واحد للجميع.
      </p>
      <Section id="holds" title="ما تحمله الصيغة">
        <p>
          عنوان المحادثة ومجلدها وحسابها ونماذجها وتواريخها؛ وكل رسالة مع كاتبها ووقتها؛ وفي الرسالة نصها واستدعاءات
          الأدوات ونتائجها والتفكير والصور. وتبقى الفروع الناتجة عن الرجوع إلى الوراء.
        </p>
      </Section>
      <Section id="keeps" title="ما يبقى كما كان">
        <p>
          كل ما يكتبه وكيل ولا يفهمه Tether.ai يُحمل معه دون تغيير، فلا يضيع شيء حين تعدّل المحادثة في وكيلها نفسه.
          والشكل الكامل في <Link to={h("uir")}>مرجع الصيغة</Link>.
        </p>
      </Section>
      <Section id="transfer" title="كيف يستخدمها النقل">
        <p>
          تُقرأ المحادثة المصدر في الصيغة المحايدة، وتُحوَّل أسماء الأدوات إلى أسماء الوكيل المستهدف، ويُسرد كل ما لا
          يمكن نقله، ثم يكتب الوكيل المستهدف محادثة جديدة بصيغته. وبعد ذلك تُقرأ من جديد وتُقارن.
        </p>
      </Section>
    </DocPage>
  );
}
