import { Code, Section, Table } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("cli", "ar");

/** Keeps an option such as --host from breaking after its dashes; the text around it wraps as usual. */
const whole = (text: string) =>
  text.split(/(--[a-z-]+)/).map((part, i) =>
    i % 2 ? (
      <span key={i} dir="ltr" className="inline-block whitespace-nowrap">
        {part}
      </span>
    ) : (
      part
    ),
  );

const commands = (label: string, rows: [string, string][]) => (
  <Table
    label={label}
    head={["الأمر", "ما يفعله"]}
    rows={rows.map(([command, does]) => [<Code key="c">{command}</Code>, whole(does)])}
  />
);

export default function Cli() {
  return (
    <DocPage id="cli">
      <p>
        ينفّذ الأمر <Code>tether</Code> الإجراءات الأساسية بلا متصفح. وأضف <Code>--help</Code> إلى أي أمر لترى
        خياراته.
      </p>
      <Section id="server" title="الخادم والإعداد">
        {commands("أوامر الخادم والإعداد", [
          ["tether", "يشغّل الخادم ويفتح المتصفح، مثل tether serve"],
          ["tether serve", "يشغّل الخادم. الخيارات: --host و--port و--no-browser و--read-only"],
          ["tether init", "يعرض الوكلاء والحسابات التي وجدها، بأسمائها وبريدها"],
          ["tether doctor", "إصدارات الوكلاء والمجلدات وحالة المراقب وأي شيء لم يُتحقق منه"],
          ["tether index rebuild", "يحذف فهرس البحث ويبنيه من جديد"],
          ["tether admin show", "اسم مستخدم المدير ومتى تغيّرت كلمة المرور آخر مرة"],
          ["tether admin reset-password", "يعيّن كلمة مرور جديدة ويُخرجك من كل مكان (--generate يولّد واحدة)"],
        ])}
      </Section>
      <Section id="sessions" title="المحادثات">
        {commands("أوامر المحادثات", [
          ["tether list", "يسرد المحادثات. المرشِّحات: --agent و--account و--project و--since"],
          ["tether search <query>", "بحث في النص الكامل، بالمرشِّحات نفسها في التطبيق"],
          ["tether show <key>", "يطبع محادثة"],
          ["tether export <key> --format md|uir", "يصدّر بصيغة Markdown أو JSON"],
          ["tether fork|prune|delete|rename <key>", "يغيّر محادثة"],
          ["tether transfer <key> --to <agent>[:profile]", "يرسل إلى وكيل آخر. الخيارات: --cwd PATH و--title"],
          ["tether handoff <key> --to <agent>", "يبدأ محادثة جديدة هناك من موجز قصير. الخيارات: --file يكتب HANDOFF.md بدلًا من ذلك، و--print يعرضه فقط، و--model"],
          ["tether share <key>", "يكتب حزمة .tether. الخيارات: -o FILE و--by NAME و--note TEXT و--hide TEXT (يمكن تكراره) و--hide-from FILE و--yes و--force"],
          ["tether open <file>", "يفحص حزمة أرسلها إليك أحدهم، ويطبع معرّفها"],
          ["tether import <id> --to <agent>", "يضيف حزمة مفتوحة إلى وكيل. الخيارات: --cwd PATH، وهو مجلدك لها؛ و--title"],
        ])}
      </Section>
      <Section id="more" title="المهارات وMCP والحسابات والسجل">
        {commands("أوامر المهارات وMCP والحسابات والسجل", [
          ["tether skills list|show|copy|delete|sync", "العمل مع المهارات، وإصلاح الاختلاف في مجموعة مزامنة (تجريبي)"],
          ["tether mcp list|show|copy|edit|enable|disable|delete|sync", "العمل مع خوادم MCP، وإصلاح الاختلاف في مجموعة مزامنة (تجريبي)"],
          ["tether accounts list|move|copy", "حساباتك، ونقل المحادثات أو نسخها بين حسابات Claude Desktop"],
          ["tether accounts share-history <folder> <folder>", "يجعل ملفات Claude Code الشخصية تتشارك سجلًا واحدًا"],
          ["tether history", "كل تغيير أُجري"],
          ["tether undo <op-id>", "يتراجع عن تغيير"],
          ["tether gc", "يزيل اللقطات التي تجاوزت حدودها"],
        ])}
      </Section>
      <Section id="contributors" title="للمساهمين">
        {commands("أوامر المساهمين", [["tether dev scrub|new-adapter", "يُخفي هوية بيانات الاختبار؛ ويبدأ محوّلًا جديدًا"]])}
      </Section>
      <Section id="conventions" title="كل أمر">
        <p>
          يطبع <Code>--json</Code> ناتجًا للسكربتات. وكل تغيير يطبع خطته ويسأل أولًا: يتخطى <Code>--yes</Code> السؤال،
          ويتوقف <Code>--dry-run</Code> بعد الخطة. ويمكن اختصار مفتاح المحادثة إلى أي بداية فريدة منه من ستة أحرف
          فأكثر. وتقبل <Code>delete</Code> و<Code>transfer</Code> و<Code>handoff</Code> و<Code>export</Code> عدة مفاتيح.
        </p>
        <Table
          label="رموز الخروج"
          head={["رمز الخروج", "المعنى"]}
          rows={[
            ["0", "نجاح"],
            ["1", "خطأ"],
            ["2", "استخدام خاطئ"],
            ["3", "محظور: الوكيل يعمل، أو وضع القراءة فقط"],
            ["4", "تعارض: تغيّر ملف، أو الاسم مأخوذ"],
          ]}
        />
      </Section>
    </DocPage>
  );
}
