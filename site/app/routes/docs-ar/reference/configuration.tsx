import { Code, Path, Section, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("configuration", "ar");

export default function Configuration() {
  return (
    <DocPage id="configuration">
      <p>
        الإعدادات في <Path>~/.tether/config.toml</Path>. ولكل إعداد قيمة افتراضية، فيمكن أن
        يكون الملف فارغًا أو غير موجود.
      </p>
      <Section id="file" title="ملف الإعدادات">
        <CodeBlock
          lang="toml"
          code={`[server]
host = "127.0.0.1"
port = 8765
open_browser = true
allowed_hosts = []        # extra names the server answers to
trusted_proxies = []      # reverse proxies whose forwarded headers are trusted

[auth]
idle_timeout_hours = 12
session_max_days = 30

[[profiles]]              # a folder Tether.ai does not find by itself
agent = "claude"
path = "~/work/claude"

[adapters.cursor]
enabled = false           # leave an agent out

[index]
tool_output_max_chars = 4000
exclude_projects = ["~/scratch/*"]

[safety]
retention_days = 30
retention_gb = 2
live_window_seconds = 10  # a file changed this recently counts as in use

[handoff]
summariser = "rules"      # or "model"
provider = "anthropic"    # anthropic | openai-compatible
model = ""
api_key_env = "ANTHROPIC_API_KEY"  # the key itself is never stored
base_url = ""

[sharing]
display_name = ""         # empty: git config user.name
project_roots = ["~/code"]
max_package_mb = 500

[[sync.skills]]           # a sync group; the Skills screen writes it for you
name = "core"
skills = ["code-review"]
profiles = ["claude:~/.claude", "codex:~/.codex"]
source = "claude:~/.claude"`}
        />
      </Section>
      <Section id="environment" title="متغيرات البيئة">
        <Table
          label="متغيرات البيئة"
          head={["المتغير", "ما يفعله"]}
          rows={[
            [<Code key="v">TETHER_HOME</Code>, "مجلد البيانات، بدل ~/.tether"],
            [<Code key="v">TETHER_HOME_MAP</Code>, "يعرض مسارات الحاوية كما هي على جهازك"],
            [<Code key="v">TETHER_ADMIN_USERNAME</Code>, "ينشئ المدير عند بدء التشغيل، مع المتغير التالي"],
            [<Code key="v">TETHER_ADMIN_PASSWORD_FILE</Code>, "ملف فيه كلمة المرور تلك"],
            [<Code key="v">TETHER_READ_ONLY</Code>, "يعطّل كل تغيير"],
            [<Code key="v">TETHER_LOG_LEVEL</Code>, "مقدار ما يُسجَّل؛ والافتراضي INFO"],
            [<Code key="v">CLAUDE_CONFIG_DIR</Code>, "مجلد إضافي لـ Claude Code"],
            [<Code key="v">CODEX_HOME</Code>, "مجلد إضافي لـ Codex"],
          ]}
        />
        <p>
          ويمكن ضبط أي إعداد في الملف أيضًا بالشكل <Code>TETHER_SECTION__KEY</Code>، مثل{" "}
          <Code>TETHER_SERVER__PORT</Code>.
        </p>
      </Section>
    </DocPage>
  );
}
