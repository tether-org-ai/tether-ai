import { Code, Path, Section } from "../../../components/docs/blocks";
import { DocPage } from "../../../components/docs/DocPage";
import { FileTree } from "../../../components/docs/FileTree";
import { pageMeta } from "../../../meta";

export const meta = () => pageMeta("data-folder", "ar");

export default function DataFolder() {
  return (
    <DocPage id="data-folder">
      <p>
        يحتفظ Tether.ai بملفاته في <Path>~/.tether</Path>، أو في المجلد الذي يسمّيه <Code>TETHER_HOME</Code>. ولا يقرؤه
        إلا مستخدمك.
      </p>
      <Section id="contents" title="ما فيه">
        <FileTree
          label="مجلد البيانات"
          entries={[
            {
              name: "~/.tether/",
              children: [
                { name: "config.toml", note: "إعداداتك وأسماء الملفات الشخصية" },
                { name: "index.db", note: "فهرس البحث؛ يمكن حذفه بأمان" },
                { name: "history.db", note: "حساب المدير وسجل تغييراتك" },
                { name: "snapshots/", note: "نسخ تُؤخذ قبل التغييرات" },
                { name: "plans/", note: "تغييرات تنتظر موافقتك" },
                { name: "inbox/", note: "حزم فتحتها" },
                { name: "run/", note: "معرّف عملية الخادم وقفل الكتابة" },
                { name: "logs/", note: "بلا نص رسائل ولا أسرار" },
              ],
            },
          ]}
        />
      </Section>
      <Section id="backup" title="انسخ احتياطيًا وأزِل">
        <p>
          لنقل إعداداتك وسجلك إلى جهاز آخر، انسخ المجلد. ولإزالة Tether.ai كليًا، ألغِ تثبيته واحذف المجلد. وملفات
          وكلائك ليست جزءًا منه.
        </p>
      </Section>
    </DocPage>
  );
}
