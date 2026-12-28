import { Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("the-index", "ar");

export default function TheIndex() {
  return (
    <DocPage id="the-index">
      <p>
        ليسرد Tether.ai آلاف المحادثات ويبحث فيها بسرعة، يحتفظ بفهرس في <Path>~/.tether/index.db</Path>. وتبقى ملفات
        وكلائك هي الحقيقة.
      </p>
      <Section id="live" title="يتبع ملفاتك">
        <p>
          ما دام الخادم يعمل، تظهر المحادثات الجديدة والمتغيرة من تلقاء نفسها خلال ثوانٍ. ولا يُقرأ من جديد إلا ما
          تغيّر.
        </p>
      </Section>
      <Section id="rebuild" title="احذفه في أي وقت">
        <p>تقرأ إعادة البناء ملفات وكلائك من البداية ولا تفقد شيئًا.</p>
        <CodeBlock code="tether index rebuild" lang="shell" />
        <p>وإذا تلف الفهرس يومًا، يبنيه Tether.ai من جديد بنفسه.</p>
      </Section>
      <Section id="kept" title="ما يُحفظ في مكان آخر">
        <p>
          حساب المدير وسجل تغييراتك ومن شارك كل محادثة مستوردة موجودة في <Path>history.db</Path>، الذي لا يُعاد بناؤه
          أبدًا. وإعداداتك في <Path>config.toml</Path>.
        </p>
      </Section>
    </DocPage>
  );
}
