import { Code, Section, Table } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { FileTree } from "../../../components/docs/FileTree";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("tether-file", "ar");

export default function TetherFile() {
  return (
    <DocPage id="tether-file">
      <p>
        ملف <Code>.tether</Code> أرشيف zip يحمل محادثة واحدة. ويمكن فتحه بأي أداة zip.
      </p>
      <Section id="layout" title="داخل الأرشيف">
        <FileTree
          label="ملفات الحزمة"
          entries={[
            { name: "manifest.json", note: "من ومتى ومن أين؛ وهو الأول دائمًا" },
            { name: "session.uir.json", note: "المحادثة، مع السجل الأصلي لكل رسالة" },
            { name: "media/", note: "الصور التي تشير إليها المحادثة" },
          ]}
        />
      </Section>
      <Section id="manifest" title="بيان الحزمة">
        <Table
          label="حقول البيان"
          head={["الحقل", "ما يحمله"]}
          rows={[
            [<Code key="f">shared_by</Code>, "الاسم الذي اختاره المرسل؛ وليس بريدًا إلا إذا كتبه"],
            [<Code key="f">shared_at</Code>, "متى أُنشئت"],
            [<Code key="f">note</Code>, "رسالة المرسل، إن وُجدت"],
            [<Code key="f">source</Code>, "الوكيل وإصداره ومعرّف المحادثة"],
            [<Code key="f">cwd</Code>, "مجلد عمل المرسل"],
            [<Code key="f">repo</Code>, "عنوان المستودع البعيد بلا بيانات اعتماد، والفرع والالتزام والتغييرات غير الملتزَم بها"],
            [<Code key="f">counts</Code>, "الرسائل واستدعاءات الأدوات والصور"],
            [<Code key="f">redactions</Code>, "كم نصًا أخفاه المرسل"],
            [<Code key="f">files</Code>, "بصمة (hash) كل ملف، تُفحص عند الفتح"],
          ]}
        />
      </Section>
      <Section id="checks" title="ما يُفحص عند الفتح">
        <p>
          الحجم (500 ميجابايت افتراضيًا)، وألا يخرج أي مدخل خارج الأرشيف، وألا توجد روابط، وأن تطابق كل بصمة. والفتح لا
          يضيف شيئًا إلى أي وكيل.
        </p>
      </Section>
    </DocPage>
  );
}
