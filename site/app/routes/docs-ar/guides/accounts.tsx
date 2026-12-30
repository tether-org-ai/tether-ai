import accounts from "../../../assets/screens/accounts.webp";
import { Code, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("accounts", "ar");

export default function Accounts() {
  return (
    <DocPage id="accounts">
      <p>
        <strong>الملف الشخصي</strong> هو هوية وكيل واحدة على جهازك: مجلد إعدادات، أو حساب داخل تطبيق سطح مكتب. وتسردها
        شاشة <strong lang="en">Accounts</strong> مع المحادثات التي يحتفظ بها كل منها.
      </p>
      <Screen
        src={accounts}
        width={1186}
        height={640}
        alt="شاشة الحسابات: ملفات شخصية مجمّعة حسب الوكيل، لكل منها اسم حسابها وبريده ومجلدها وعدد محادثاتها"
        caption="ملفات شخصية مجمّعة حسب الوكيل، مع الحساب والمجلد وعدد المحادثات في كل منها."
      />
      <Section id="found" title="كيف تُكتشف">
        <p>
          يجد Tether.ai المجلد <Path>~/.claude</Path> وأي مجلد <Path>~/.claude-*</Path>، والمجلد <Path>~/.codex</Path>{" "}
          وأي مجلد <Path>~/.codex-*</Path>، وكل حساب في Claude Desktop، ومجلد بيانات كل وكيل آخر. وتُضمَّن المجلدات
          التي يسمّيها <Code>CLAUDE_CONFIG_DIR</Code> و<Code>CODEX_HOME</Code>. ويمكنك إضافة مجلد من الإعدادات.
        </p>
      </Section>
      <Section id="names" title="الأسماء">
        <p>
          لكل حساب الاسم الذي يحتفظ به وكيلك له، وتحته بريده ومؤسسته. والحساب الذي لا اسم له يُسمّى <Code>Account1</Code>{" "}
          و<Code>Account2</Code> وهكذا، ويبقى بريده، إن وُجد، يميّزه عن غيره. يعرض Tether.ai هذه الأسماء ولا يغيّرها.
        </p>
      </Section>
      <Section id="wrong" title="محادثة تحت حساب خاطئ">
        <p>
          يحتفظ Claude Code بمحادثات كل الحسابات في مجلد واحد. ويعرض Tether.ai حساب Claude Desktop الذي تضم قائمته
          المحادثة، وإلا فالحساب المسجَّل في المحادثة نفسها، وإلا فحساب المجلد نفسه.
        </p>
      </Section>
      <Section id="shared-history" title="سجل واحد مشترك">
        <p>
          يمكن لعدة ملفات شخصية في Claude Code أن تحفظ محادثاتها في مجلد واحد، فيرى كل منها محادثات الجميع. أغلق Claude Code
          فيها، ثم اختر <strong lang="en">Share history</strong>. تنتقل المحادثات إلى <Path>~/.claude-shared/projects</Path>{" "}
          أو إلى مجلد تختاره، ويحتفظ كل ملف شخصي بتسجيل دخوله وإعداداته ومهاراته. ويعيد التراجع إلى كل ملف شخصي محادثاته.
          وهذا غير متاح في Docker.
        </p>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock
          code={"tether accounts list\ntether accounts share-history ~/.claude ~/.claude-work --dry-run"}
          lang="shell"
        />
      </Section>
    </DocPage>
  );
}
