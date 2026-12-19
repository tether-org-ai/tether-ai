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
      - \${HOME}/.claude:/host-home/.claude:ro
      - \${HOME}/.claude.json:/host-home/.claude.json:ro
      - \${HOME}/.config/Claude:/host-home/.config/Claude:ro
      - \${HOME}/.codex:/host-home/.codex:ro
    restart: unless-stopped`}
        />
        <p>
          احذف ربط أي وكيل ليس عندك: كان Docker سينشئ المجلد مملوكًا للمستخدم root. وأضف ربطًا لكل وكيل آخر تستخدمه؛
          ومجلداتهم في <Link to={h("agents")}>صفحات الوكلاء</Link>.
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
      <Section id="changes" title="اسمح بالتغييرات">
        <p>
          مع <Code>:ro</Code> تستطيع الحاوية أن تعرض كل شيء ولا تغيّر شيئًا. أزل <Code>:ro</Code> من المجلدات التي
          تريد أن يستطيع Tether.ai تغييرها.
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
