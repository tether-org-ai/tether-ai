import { Code, Section, Table } from "../../../components/docs/blocks";
import { CodeBlock } from "../../../components/docs/CodeBlock";
import { DocPage } from "../../../components/docs/DocPage";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("uir", "ar");

export default function Uir() {
  return (
    <DocPage id="uir">
      <p>
        UIR (التمثيل الوسيط الشامل) هو صيغة المحادثة المحايدة. وتصدير محادثة بصيغة JSON يعطيك هذا الشكل.
      </p>
      <Section id="session" title="المحادثة">
        <CodeBlock
          lang="json"
          code={`{
  "uir_version": "1.0",
  "id": "…",
  "source": { "agent": "claude", "agent_version": "…", "native_id": "…", "paths": ["…"] },
  "title": "Fix login test",
  "cwd": "/home/me/code/api",
  "account": null,
  "created_at": "2026-11-02T09:14:00Z",
  "updated_at": "2026-11-02T10:02:00Z",
  "messages": [],
  "passthrough": [],
  "dropped": []
}`}
        />
      </Section>
      <Section id="messages" title="الرسائل والكتل">
        <p>
          للرسالة <Code>id</Code> و<Code>parent_id</Code> ودور (<Code>user</Code> أو <Code>assistant</Code> أو{" "}
          <Code>system</Code> أو <Code>tool</Code>) ووقت ونموذج واستهلاك رموز حيث يُسجَّل وقائمة كتل. وتصنع الآباء شجرة؛
          ويمتد المسار النشط من الرسالة الأولى إلى أحدث ورقة.
        </p>
        <Table
          label="كتل المحتوى"
          head={["الكتلة", "ما تحمله"]}
          rows={[
            [<Code key="c">text</Code>, "النص"],
            [<Code key="c">tool_call</Code>, "معرّف الاستدعاء واسم الأداة ومدخلاتها"],
            [<Code key="c">tool_result</Code>, "معرّف الاستدعاء والمخرجات وهل فشل"],
            [<Code key="c">thinking</Code>, "النص، وهل وقّعه المزوّد"],
            [<Code key="c">image</Code>, "نوع الوسائط وملف أو بيانات"],
          ]}
        />
      </Section>
      <Section id="rules" title="القواعد">
        <p>
          لكل استدعاء أداة نتيجة واحدة بالمعرّف نفسه لاحقًا على المسار النشط. والسجلات الأصلية التي لا مكان لها في
          الصيغة تُحفظ في <Code>passthrough</Code>. وما عجز النقل عن حمله يُسرد في <Code>dropped</Code> مع السبب.
          والحقول الاختيارية الجديدة ترفع الإصدار الفرعي؛ وحذف حقل أو إعادة تسميته يرفع الإصدار الرئيسي.
        </p>
      </Section>
    </DocPage>
  );
}
