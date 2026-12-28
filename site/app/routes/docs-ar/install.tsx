import { Link } from "react-router";
import { Code, Path, Section, Steps } from "../../components/docs/blocks";
import { CodeBlock } from "../../components/docs/CodeBlock";
import { DocPage } from "../../components/docs/DocPage";
import { useHref } from "../../i18n";
import { pageMeta } from "../../meta";

export const meta = () => pageMeta("install", "ar");

export default function Install() {
  const h = useHref();
  return (
    <DocPage id="install">
      <p>
        يعمل Tether.ai على Linux وmacOS وWindows. ثبّته بـ <a href="https://docs.astral.sh/uv/">uv</a> أو pip أو
        pipx، أو شغّله في Docker.
      </p>
      <Section id="install" title="ثبّته">
        <CodeBlock code={"uv tool install tether-hub\ntether"} lang="shell" />
        <p>
          يضع الأمر الأول <Code>tether</Code> في مسارك، ويعمل <Code>pipx install tether-hub</Code> أيضًا. وإذا شغّلت{" "}
          <Code>tether</Code> بلا وسائط بدأ الخادم على <Code>http://127.0.0.1:8765</Code> وفتح المتصفح، مثل{" "}
          <Code>tether serve</Code>. أوقفه بـ <Code>Ctrl+C</Code>.
        </p>
        <p>
          وإن ظهر في الطرفية أن الأمر <Code>tether</Code> غير موجود، فنفّذ <Code>uv tool update-shell</Code> وافتح طرفية
          جديدة. وللترقية استخدم <Code>uv tool upgrade tether-hub</Code>.
        </p>
      </Section>
      <Section id="try" title="تريد تجربته فقط؟">
        <CodeBlock code="uvx tether-hub" lang="shell" />
        <p>
          ينزّل <Code>uvx</Code> برنامج Tether.ai في بيئة مخزّنة مؤقتًا ويشغّله، دون أن يضيف الأمر <Code>tether</Code> إلى
          جهازك. ويبقى حساب المدير وسجلّك محفوظين في <Path>~/.tether</Path>، فتجدهما إن ثبّته لاحقًا.
        </p>
      </Section>
      <Section id="pip" title="ثبّته بـ pip">
        <p>
          تحتاج إلى Python 3.11 أو أحدث. وعلى Ubuntu وDebian ثبّت الحزمة <Code>python3-venv</Code> أولًا. وعلى macOS نزّل
          Python من python.org أو Homebrew، فالنسخة التي توفّرها Apple أقدم.
        </p>
        <CodeBlock
          code={"python3 -m venv ~/tether-env\n~/tether-env/bin/pip install tether-hub\n~/tether-env/bin/tether"}
          lang="shell"
        />
        <p>
          ينشئ الأمر الأول بيئة افتراضية، وهي مجلد يُبقي Tether.ai منفصلًا عن Python الخاص بنظامك. ومن دونها ترفض أنظمة
          كثيرة <Code>pip install</Code>. أما الأمر الأخير فيشغّل Tether.ai، الآن وفي كل مرة لاحقة.
        </p>
        <p>وعلى Windows، في PowerShell:</p>
        <CodeBlock
          code={
            'py -m venv "$env:USERPROFILE\\tether-env"\n& "$env:USERPROFILE\\tether-env\\Scripts\\pip" install tether-hub\n& "$env:USERPROFILE\\tether-env\\Scripts\\tether"'
          }
          lang="powershell"
        />
        <p>
          وللترقية استخدم <Code>~/tether-env/bin/pip install --upgrade tether-hub</Code>.
        </p>
      </Section>
      <Section id="docker" title="شغّله بـ Docker">
        <p>
          الصورة هي <Code>ghcr.io/tether-org-ai/tether-ai</Code>، لمعالجات Intel وARM. يشغّلها ملف Compose النموذجي
          بحسابك أنت، ويربط مجلدات وكلائك للقراءة فقط، وينشر المنفذ على <Code>127.0.0.1</Code> فقط.
        </p>
        <Steps>
          <li>
            نزّل ملف Compose.
            <CodeBlock
              code={
                "curl -fsSL https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docker/compose.yaml -o compose.yaml"
              }
              lang="shell"
            />
          </li>
          <li>
            شغّله بحسابك أنت.
            <CodeBlock code="TETHER_UID=$(id -u) TETHER_GID=$(id -g) docker compose up -d" lang="shell" />
          </li>
          <li>
            اقرأ رابط الإعداد ورمزه المستخدم مرة واحدة في السجل.
            <CodeBlock code="docker compose logs tether" lang="shell" />
          </li>
        </Steps>
        <p>
          على macOS، عدّل <Path>compose.yaml</Path> ليربط <Path>~/Library/Application Support/Claude</Path> بدل{" "}
          <Path>~/.config/Claude</Path>: السطر موجود فيه، معلَّقًا. ويشرح <Link to={h("docker")}>دليل Docker</Link>{" "}
          الباقي.
        </p>
      </Section>
      <Section id="next" title="بعد ذلك">
        <p>
          <Link to={h("first-run")}>أنشئ حساب المدير</Link>. وإذا بدا شيء خاطئًا فشغّل <Code>tether doctor</Code>:
          يعرض الإصدار، وأين يبحث Tether.ai عن الوكلاء، وما وجده.
        </p>
      </Section>
    </DocPage>
  );
}
