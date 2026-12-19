import { Link } from "react-router";
import addShared from "../../../assets/screens/add-shared.webp";
import shareSession from "../../../assets/screens/share-session.webp";
import { Code, Note, Path, Section, Steps } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("share-sessions", "ar");

export default function ShareSessions() {
  const h = useHref();
  return (
    <DocPage id="share-sessions">
      <p>
        سلّم محادثة لزميل في ملف <Code>.tether</Code> واحد. يكتب Tether.ai الملف ويقرؤه، وترسله أنت بالطريقة التي
        تريد. لا يُرفع شيء إلى أي مكان.
      </p>
      <Section id="share" title="شارك محادثة">
        <Steps>
          <li>
            افتح المحادثة واختر <strong lang="en">Share</strong>.
          </li>
          <li>تحقق من الاسم الذي سيراه الشخص الآخر، وأضف ملاحظة إن شئت.</li>
          <li>راجع القيم التي تبدو أسرارًا. كلها مخفية ما لم تُلغِ تحديدها.</li>
          <li>
            اختر <strong lang="en">Save package</strong>.
          </li>
        </Steps>
        <Screen
          src={shareSession}
          width={796}
          height={667}
          alt="نافذة المشاركة: اسم الملف وحجمه، وما سيحصل عليه الشخص الآخر، والاسم الذي سيراه، وملاحظة، وقيمتان تبدوان سرَّين محدَّدتان للإخفاء"
          caption="تكتب المشاركة ملفًا واحدًا. القيم التي تبدو أسرارًا محدَّدة للإخفاء؛ ألغِ تحديد ما تريد إبقاءه."
        />
        <Note>
          فحص الأسرار عون وليس ضمانًا. تحوي المحادثة ما قلتَه أنت والوكيل وما قرأتماه: اطّلع عليها قبل أن ترسلها.
        </Note>
      </Section>
      <Section id="open" title="افتح حزمة">
        <p>
          استوردها، أو أسقطها على التطبيق. سترى من شاركها ومتى ومن أي وكيل وحالة المستودع، ويمكنك قراءة المحادثة كلها قبل
          أن تضيفها إلى أي مكان.
        </p>
        <Screen
          src={addShared}
          width={855}
          height={698}
          alt="نافذة إضافة محادثة مشاركة: من شاركها، والوكلاء الذين يمكن إضافتها إليهم، وأين وُجد الكود، وما الذي سيتغير"
          caption="فتح حزمة: من شاركها، وأي وكلائك يمكنه استقبالها، وكيف تقارن نسختك من الكود بنسختهم."
        />
        <p>
          إذا كان عندك المستودع نفسه، يقترح Tether.ai مجلدك ويعدّل المسارات لتطابقه. ويخبرك هل الالتزام المشارَك موجود،
          ويعطيك أمر <Code>git</Code>؛ ولا يغيّر مستودعك بنفسه أبدًا. ثم اختر الوكيل الذي تضيف إليه المحادثة. ويمكن أن
          يكون غير وكيل المرسل.
        </p>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock
          code={'tether share 3f9a2c -o fix-login.tether --note "Stuck on the last test"\ntether import fix-login.tether --to claude'}
          lang="shell"
        />
        <p>
          ما داخل الملف موصوف في <Link to={h("tether-file")}>صيغة .tether</Link>. وتُحفظ الحزم المفتوحة في{" "}
          <Path>~/.tether/inbox/</Path>.
        </p>
      </Section>
    </DocPage>
  );
}
