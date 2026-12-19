import mcpServers from "../../../assets/screens/mcp-servers.webp";
import { Code, Note, Section } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { Screen } from "../../../components/docs/Screen";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("mcp-servers", "ar");

export default function McpServers() {
  return (
    <DocPage id="mcp-servers">
      <p>
        تعرض شاشة <strong lang="en">MCP</strong> كل خادم MCP أعدّه وكلاؤك، بصف لكل خادم وعمود لكل ملف إعدادات.
      </p>
      <Section id="compare" title="قارن">
        <p>
          تقول الخلية: معدّ، أو بإعدادات مختلفة، أو غير معدّ. وحيث يقرأ وكيلان الملف نفسه، مثل Cursor وCursor CLI،
          يتشاركان عمودًا.
        </p>
        <Screen
          src={mcpServers}
          width={1186}
          height={685}
          alt="شاشة خوادم MCP: خوادم محدَّدة للنسخ إلى Codex، ولوحة جانبية تعاين التغيير في ملف إعدادات Codex مع إخفاء سر"
          caption="حدّد الخوادم لنسخها. تعاين اللوحة الجانبية التغيير الدقيق في ملف إعدادات الوكيل الآخر، وتبقى الأسرار مخفية حتى تختار Reveal."
        />
      </Section>
      <Section id="secrets" title="تبقى الأسرار مخفية">
        <p>
          تُخفى قيم البيئة والترويسات وكل ما يبدو مفتاحًا. ويُظهر <strong lang="en">Reveal</strong> قيمة واحدة في كل مرة، تُقرأ من
          ملف الوكيل نفسه.
        </p>
      </Section>
      <Section id="change" title="انسخ وعدّل واحذف">
        <p>
          انسخ الخوادم إلى وكلاء آخرين فيكتب Tether.ai كلًّا منها بصيغة الوكيل المستهدف. ولا يتغير من الملف إلا جزء MCP؛
          وتبقى إعداداتك الأخرى وتعليقاتك، وترى الفرق قبل أن يُكتب. وعدّل الخادم بنموذج أو بـ JSON خام، أو أوقفه.
        </p>
        <Note>
          بعض الوكلاء يشغّلون الخوادم المحلية (stdio) فقط. فلا يمكن نسخ خادم بعيد إليهم، ويُخبَرك بالسبب.
        </Note>
      </Section>
      <Section id="terminal" title="في الطرفية">
        <CodeBlock code={"tether mcp list\ntether mcp copy --help\ntether mcp check --help"} lang="shell" />
        <p>
          يشغّل <Code>check</Code> الخادم أو يستدعيه ويسرد أدواته. ولا يعمل إلا عندما تطلب.
        </p>
      </Section>
    </DocPage>
  );
}
