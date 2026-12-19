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
        height={667}
        alt="شاشة الحسابات: ملفات شخصية مجمّعة حسب الوكيل، لكل منها مجلدها وعدد محادثاتها، ولافتة عن محادثات لا تظهر إلا في حساب آخر"
        caption="ملفات شخصية مجمّعة حسب الوكيل، مع المجلد وعدد المحادثات في كل منها. وتنبّه لافتة إلى محادثات لا تظهر إلا في حساب آخر."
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
          حيث يخزّن الوكيل بريدك واسمك في إعدادات عادية، يُعرضان. وحيث لا يحملهما إلا تسجيل الدخول، الذي لا يفتحه
          Tether.ai أبدًا، ترى معرّفًا: سمِّ الملف الشخصي باسم مثل «العمل» أو «شخصي».
        </p>
      </Section>
      <Section id="wrong" title="محادثة تحت حساب خاطئ">
        <p>
          يحتفظ Claude Code بمحادثات كل الحسابات في مجلد واحد. ويعرض Tether.ai حساب Claude Desktop الذي تضم قائمته
          المحادثة، وإلا فالحساب المسجَّل في المحادثة نفسها، وإلا فحساب المجلد نفسه.
        </p>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock code={'tether accounts list\ntether accounts label claude:~/.claude "Work"'} lang="shell" />
      </Section>
    </DocPage>
  );
}
