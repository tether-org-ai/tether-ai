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
        تعرض شاشة <strong lang="en">MCP servers</strong> كل خادم MCP أعدّه وكلاؤك، بصف لكل خادم وعمود لكل ملف إعدادات. وتُسرد أيضًا الخوادم التي تأتي مع
        إضافات Claude وCodex.
      </p>
      <Note>هذه الشاشة تجريبية وللقراءة فقط حاليًا. ولا يغيّر الملفات منها إلا مجموعة المزامنة (أدناه).</Note>
      <Section id="compare" title="قارن">
        <p>
          تقول الخلية: معدّ، أو بإعدادات مختلفة، أو غير معدّ. وحيث يقرأ وكيلان الملف نفسه، مثل Cursor وCursor CLI،
          يتشاركان عمودًا.
        </p>
        <Screen
          src={mcpServers}
          width={1440}
          height={810}
          alt="شاشة خوادم MCP بعلامة Beta وللقراءة فقط: صف لكل خادم وعمود لكل وكيل، وإعدادات الخادم المحدَّد على اليمين مع إخفاء سره"
          caption="صف لكل خادم وعمود لكل وكيل. افتح خادمًا لترى إعداداته؛ وتبقى أسراره مخفية حتى تختار Reveal."
        />
      </Section>
      <Section id="secrets" title="تبقى الأسرار مخفية">
        <p>
          تُخفى قيم البيئة والترويسات وكل ما يبدو مفتاحًا. ويُظهر <strong lang="en">Reveal</strong> قيمة واحدة في كل مرة، تُقرأ من
          ملف الوكيل نفسه.
        </p>
      </Section>
      <Section id="sync" title="أبقها متطابقة">
        <p>
          مجموعة المزامنة قائمة من الخوادم التي يجب أن تكون نفسها في عدة أماكن، وأحد هذه الأماكن هو المصدر. اختر{" "}
          <strong lang="en">Add a group</strong> لتنشئ واحدة. بعدها تعرض الشاشة ما يختلف، ويعرض{" "}
          <strong lang="en">Fix drift</strong> التغيير قبل أن تطبّقه. لا شيء يعمل من تلقاء نفسه ولا يُحذف شيء. ويُبقي الإصلاح القيم السرية الموجودة في كل مكان.
        </p>
        <CodeBlock code="tether mcp sync --dry-run" lang="shell" />
      </Section>
      <Section id="terminal" title="انسخ وعدّل واحذف من الطرفية">
        <CodeBlock
          code={"tether mcp list\ntether mcp copy github --to codex\ntether mcp disable github\ntether mcp delete github"}
          lang="shell"
        />
        <p>
          يكتب Tether.ai الخادم المنسوخ بصيغة الوكيل المستهدف. ولا يتغير من الملف إلا جزء MCP؛ وتبقى إعداداتك الأخرى
          وتعليقاتك، وترى الفرق قبل أن يُكتب. ويبيّن <Code>tether mcp edit --help</Code> كيف تعدّل خادمًا. أما خوادم
          الإضافات فللعرض فقط.
        </p>
        <p>بعض الوكلاء يشغّلون الخوادم المحلية (stdio) فقط. فلا يمكن نسخ خادم بعيد إليهم، ويُخبَرك بالسبب.</p>
      </Section>
    </DocPage>
  );
}
