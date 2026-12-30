import { Link } from "react-router";
import { Code, Path, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { useHref } from "../../../i18n";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("docker", "ar");

export default function Docker() {
  const h = useHref();
  return (
    <DocPage id="docker">
      <p>
        تعمل الحاوية بـ Tether.ai بجوار مجلدات وكلائك، التي تربطها بها. ابدأ بالخطوات الثلاث في{" "}
        <Link to={h("install", "docker")}>صفحة التثبيت</Link>.
      </p>
      <Section id="compose" title="ملف Compose">
        <CodeBlock
          lang="yaml"
          code={`services:
  init:
    image: ghcr.io/tether-org-ai/tether-ai:latest
    user: "0:0"
    entrypoint: ["sh", "-c", "chown \${TETHER_UID:-1000}:\${TETHER_GID:-1000} /data || true"]
    volumes:
      - \${HOME}/.tether:/data
    restart: "no"
  tether:
    image: ghcr.io/tether-org-ai/tether-ai:latest
    user: "\${TETHER_UID:-1000}:\${TETHER_GID:-1000}"
    depends_on:
      init:
        condition: service_completed_successfully
    ports:
      - "127.0.0.1:\${TETHER_PORT:-8765}:8765"
    environment:
      TETHER_HOME_MAP: "\${HOME}=/host-home"
    volumes:
      - \${HOME}/.tether:/data
      - \${HOME}:/host-home:ro
      - \${HOME}/.claude:/host-home/.claude
      - \${HOME}/.config/Claude:/host-home/.config/Claude
      - \${HOME}/.codex:/host-home/.codex
      # The other agents can be read without these lines, and changed only with them:
      # - \${HOME}/.local/share/opencode:/host-home/.local/share/opencode
      # - \${HOME}/.config/opencode:/host-home/.config/opencode
      # - \${HOME}/.grok:/host-home/.grok
      # - \${HOME}/.cursor:/host-home/.cursor
      # - \${HOME}/.gemini:/host-home/.gemini
    restart: unless-stopped`}
        />
        <p>
          احذف ربط أي وكيل ليس عندك: كان Docker سينشئ المجلد مملوكًا للمستخدم root. وللوكلاء الآخرين
          الذين تستخدمهم، احذف <Code>#</Code> قبل مجلداتهم: لـ OpenCode مجلدان، وCursor CLI في <Path>.grok</Path>، وإعدادات
          Cursor وCursor CLI في <Path>.cursor</Path>، وتطبيقا Antigravity في <Path>.gemini</Path>. انظر{" "}
          <Link to={h("agents")}>صفحات الوكلاء</Link>.
        </p>
      </Section>
      <Section id="ids" title="من يملك الملفات">
        <p>
          تعمل الحاوية بمعرّف المستخدم والمجموعة اللذين تعطيها إياهما في <Code>TETHER_UID</Code> و{" "}
          <Code>TETHER_GID</Code>، فما تكتبه يخصّك أنت. وتعمل خدمة <Code>init</Code> صغيرة مرة واحدة قبل أن يبدأ
          Tether.ai وتسلّم <Path>~/.tether</Path> لذلك المستخدم، فلا مجلد تنشئه بيدك.
        </p>
      </Section>
      <Section id="paths" title="مسارات تشبه مسارات جهازك">
        <p>
          يجعل <Code>TETHER_HOME_MAP</Code> المجلدات تظهر كما هي على جهازك، فيعمل أمر الاستئناف عندما تلصقه في طرفيتك.
        </p>
      </Section>
      <Section id="changes" title="ما يستطيع رؤيته وتغييره">
        <p>
          يُربط مجلدك الرئيسي للقراءة فقط (<Code>:ro</Code>)، حتى يظهر الانتقال إلى حساب آخر فورًا. تستطيع الحاوية رؤية كل
          ملف فيه، لكن Tether.ai لا يفتح إلا مجلدات الوكلاء وملفاتهم. ومجلدات الوكلاء قابلة للكتابة، ولا تتغير إلا عندما
          تطبّق تغييرًا عرضه عليك.
        </p>
        <p>
          ولمنع كل تغيير، اضبط <Code>TETHER_READ_ONLY</Code> على <Code>"1"</Code> في الملف. ولا ترى الحاوية البرامج التي
          تعمل على حاسوبك، فأغلق الوكيل قبل أن تغيّر إعداداته.
        </p>
      </Section>
      <Section id="commands" title="شغّل أوامر داخل الحاوية">
        <CodeBlock
          code={"docker compose exec tether tether doctor\ndocker compose exec tether tether admin reset-password"}
          lang="shell"
        />
      </Section>
    </DocPage>
  );
}
