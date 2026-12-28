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
          <li>
            اكتب النص الذي يجب ألا يكون في الملف، مثل كلمة مرور أو اسم عميل: نص واحد في كل سطر، بحروفه كما هو في
            المحادثة، ومن 3 أحرف على الأقل.
          </li>
          <li>
            اختر <strong lang="en">Find this text</strong>. سترى كم مرة وُجد كل نص.
          </li>
          <li>
            اختر <strong lang="en">Proceed</strong>. يُستبدل كل نص بعبارة <Code>[hidden by sharer]</Code> ويُحفظ الملف.
            وإن لم يكن هناك ما تخفيه، يحفظه زر <strong lang="en">Save the file</strong> مباشرة.
          </li>
        </Steps>
        <Screen
          src={shareSession}
          width={640}
          height={629}
          alt="نافذة المشاركة: الاسم الذي سيراه الشخص الآخر، وملاحظة، ومربع فيه نصّان لإخفائهما، وسطر عن المستودع"
          caption="تكتب المشاركة ملفًا واحدًا. اكتب ما يجب ألا يكون فيه، وانظر كم مرة وُجد قبل أن تحفظ."
        />
        <Note>
          يُخفي Tether.ai ما تكتبه أنت فقط. فهو لا يبحث عن الأسرار، ولا يبحث في النص الموجود داخل الصور. تحوي المحادثة ما
          قلتَه أنت والوكيل وما قرأتماه: اقرأها قبل أن ترسلها.
        </Note>
      </Section>
      <Section id="open" title="افتح حزمة">
        <p>
          استوردها، أو أسقطها على التطبيق. سترى من شاركها ومتى ومن أي وكيل، ويمكنك قراءة المحادثة كلها قبل أن تضيفها إلى أي
          مكان.
        </p>
        <Screen
          src={addShared}
          width={1440}
          height={810}
          alt="محادثة مشارَكة مفتوحة في Tether.ai: من شاركها، ونص المحادثة، وملاحظة المرسل، ونموذج فيه المجلد الذي ستتبعه والحساب الذي تضاف إليه"
          caption="اقرأ المحادثة أولًا. ثم اكتب المجلد الذي تتبعه على جهازك واختر الحساب الذي تضيفها إليه."
        />
        <p>
          لإضافتها، اكتب المسار الكامل للمجلد الذي تتبعه على جهازك، واختر حسابًا. يمكن أن يكون في وكيل غير وكيل المرسل،
          وحسابات Claude Desktop في القائمة أيضًا. ويحلّ مجلدك محل مجلد المرسل في المحادثة. وترى ما سيتغير أولًا، ويمكنك
          التراجع عنه.
        </p>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock
          code={'tether share 3f9a2c -o fix-login.tether --hide "a password"\ntether open fix-login.tether\ntether import <id> --to claude --cwd ~/code/billing-api'}
          lang="shell"
        />
        <p>
          يخبرك <Code>tether share</Code> كم مرة وجد كل نص تريد إخفاءه، ويسألك قبل أن يكتب الملف. كرّر{" "}
          <Code>--hide</Code> لكل نص، أو ضع النصوص في ملف، نصًا في كل سطر، واستخدم <Code>--hide-from</Code>. ويطبع{" "}
          <Code>tether open</Code> المعرّف الذي يحتاجه <Code>tether import</Code>.
        </p>
        <p>
          ما داخل الملف موصوف في <Link to={h("tether-file")}>صيغة .tether</Link>. وتُحفظ الحزم المفتوحة في{" "}
          <Path>~/.tether/inbox/</Path>.
        </p>
      </Section>
    </DocPage>
  );
}
