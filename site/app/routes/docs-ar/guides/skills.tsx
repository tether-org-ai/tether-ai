import skills from "../../../assets/screens/skills.webp";
import { Code, Note, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("skills", "ar");

export default function Skills() {
  return (
    <DocPage id="skills">
      <p>
        المهارة مجلد فيه ملف <Path>SKILL.md</Path>. وتبيّن شاشة <strong lang="en">Skills</strong> أي وكلائك لديه أي مهارة. وتشمل المهارات التي تأتي
        مع إضافات Claude وCodex.
      </p>
      <Note>هذه الشاشة تجريبية وللقراءة فقط حاليًا. ولا يغيّر الملفات منها إلا مجموعة المزامنة (أدناه).</Note>
      <Section id="matrix" title="قارن">
        <p>
          كل صف مهارة وكل عمود ملف شخصي. وتقول الخلية: مثبَّتة، أو مختلفة، أو غير مثبَّتة، فتبرز النسخ التي تباعدت.
          افتح مهارة لتقرأ <Path>SKILL.md</Path> وترى ملفاتها.
        </p>
        <Screen
          src={skills}
          width={1440}
          height={810}
          alt="شاشة المهارات بعلامة Beta وللقراءة فقط: صف لكل مهارة وعمود لكل ملف شخصي، يبيّن المثبَّت والمختلف وغير المثبَّت، وملفات المهارة المحدَّدة على اليمين"
          caption="صف لكل مهارة وعمود لكل ملف شخصي. النقطة الممتلئة تعني أنها مثل الباقي، والحلقة تعني أن المحتوى مختلف، والنقطة المتقطعة تعني غير مثبَّتة."
        />
      </Section>
      <Section id="sync" title="أبقها متطابقة">
        <p>
          مجموعة المزامنة قائمة من المهارات التي يجب أن تكون نفسها في عدة أماكن، وأحد هذه الأماكن هو المصدر. اختر{" "}
          <strong lang="en">Add a group</strong> لتنشئ واحدة. بعدها تعرض الشاشة ما يختلف، ويعرض{" "}
          <strong lang="en">Fix drift</strong> التغيير قبل أن تطبّقه. لا شيء يعمل من تلقاء نفسه ولا يُحذف شيء.
        </p>
        <CodeBlock code="tether skills sync --dry-run" lang="shell" />
      </Section>
      <Section id="terminal" title="انسخ واحذف من الطرفية">
        <CodeBlock
          code={"tether skills list\ntether skills show code-review\ntether skills copy code-review --to codex\ntether skills delete code-review"}
          lang="shell"
        />
        <p>
          انسخ مهارة إلى وكيل أو أكثر، لحسابك كله أو لمشروع واحد، نسخةً حقيقية أو رابطًا بالخيار <Code>--link</Code>.
          وتُنسخ كما هي، ولا تُحوَّل أبدًا؛ وإذا كان الوكيل المستهدف لا يدعم شيئًا فيها، تُخبَر قبل أن يُكتب أي شيء.
          أما مهارات الإضافات فللعرض فقط.
        </p>
      </Section>
    </DocPage>
  );
}
