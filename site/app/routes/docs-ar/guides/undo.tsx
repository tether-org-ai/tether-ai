import { Link } from "react-router";
import { Code, Note, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("undo", "ar");

export default function Undo() {
  const h = useHref();
  return (
    <DocPage id="undo">
      <p>
        قبل أن يغيّر Tether.ai أي شيء، ينسخ كل ملف سيمسّه التغيير. فيمكن التراجع عن كل تغيير ما دامت تلك النسخة
        موجودة.
      </p>
      <Section id="history" title="تراجع عن تغيير">
        <p>
          بعد التغيير مباشرة تعرض رسالة خيار <strong lang="en">Undo</strong>. وفي وقت لاحق افتح <strong lang="en">History and trash</strong>{" "}
          وتراجع عنه من القائمة. وإذا تغيّر أحد الملفات منذ ذلك، تُخبَر بأيها، وتقرر أنت هل تتابع.
        </p>
      </Section>
      <Section id="trash" title="استعد محادثة محذوفة">
        <p>
          يسرد تبويب <strong lang="en">Deleted items</strong> ما حذفته. و<strong lang="en">Restore</strong> يعيده.
        </p>
      </Section>
      <Section id="kept" title="كم تُحفظ النسخ">
        <p>
          30 يومًا، أو حتى 2 جيجابايت، أيهما يمتلئ أولًا. والحدّان في <Link to={h("configuration")}>ملف إعداداتك</Link>.
        </p>
        <Note>يعمل التراجع على التغييرات التي أُجريت عبر Tether.ai. ولا يستطيع التراجع عما فعله وكيل بنفسه.</Note>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock code={"tether history\ntether undo <op-id>\ntether gc"} lang="shell" />
        <p>
          يزيل <Code>gc</Code> النسخ التي تجاوزت الحدود الآن. وكيف يصير التغيير آمنًا في{" "}
          <Link to={h("safe-changes")}>التغييرات الآمنة</Link>.
        </p>
      </Section>
    </DocPage>
  );
}
