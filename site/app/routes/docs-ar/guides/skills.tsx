import skills from "../../../assets/screens/skills.webp";
import { Code, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("skills", "ar");

export default function Skills() {
  return (
    <DocPage id="skills">
      <p>
        المهارة مجلد فيه ملف <Path>SKILL.md</Path>. وتبيّن شاشة <strong lang="en">Skills</strong> أي وكلائك لديه أي مهارة.
      </p>
      <Section id="matrix" title="قارن">
        <p>
          كل صف مهارة وكل عمود ملف شخصي. وتقول الخلية: مثبَّتة، أو مختلفة، أو غير مثبَّتة، فتبرز النسخ التي تباعدت.
          افتح مهارة لتقرأ <Path>SKILL.md</Path> وترى ملفاتها.
        </p>
        <Screen
          src={skills}
          width={1198}
          height={671}
          alt="شاشة المهارات: صف لكل مهارة وعمود لكل ملف شخصي، يبيّن المثبَّت والمختلف وغير المثبَّت، وملفات المهارة المحدَّدة على اليمين"
          caption="صف لكل مهارة وعمود لكل ملف شخصي. النقطة الممتلئة تعني أنها مثل الباقي، والحلقة تعني أن المحتوى مختلف، والنقطة المتقطعة تعني غير مثبَّتة."
        />
      </Section>
      <Section id="copy" title="انسخ وعدّل واحذف">
        <p>
          انسخ مهارة إلى وكيل أو أكثر، لحسابك كله أو لمشروع واحد، نسخةً حقيقية أو رابطًا. وتُنسخ المهارة كما هي، ولا
          تُحوَّل أبدًا؛ وإذا كان الوكيل المستهدف لا يدعم شيئًا فيها، تُخبَر قبل أن يُكتب أي شيء. ويمكنك تعديل مهارة في
          المحرر المدمج، أو إنشاء واحدة، أو حذفها من وكيل واحد أو من كلهم.
        </p>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock code={"tether skills list\ntether skills show code-review\ntether skills copy --help"} lang="shell" />
        <p>
          يُبقي <Code>tether skills sync</Code> مجموعة مختارة من المهارات متطابقة بين وكلاء مختارين.
        </p>
      </Section>
    </DocPage>
  );
}
