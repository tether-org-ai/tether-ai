// The title and description of each documentation page in Arabic, by the id of its English page. A page is in TRANSLATED
// (locale.ts) only when it is listed here and has its Arabic page file under routes/docs-ar/.

export type PageText = { title: string; description: string };

const agentText = (name: string): PageText => ({
  title: name,
  description: `أين يحتفظ ${name} ببياناته، وما يقرؤه Tether.ai ويمكنه تغييره، وما لا يفتحه أبدًا، وكيف تستأنف المحادثة.`,
});

export const DOCS_AR: Record<string, PageText> = {
  docs: {
    title: "التوثيق",
    description: "ما هو Tether.ai، ومن أين تبدأ، ومع أي وكلاء برمجة يعمل.",
  },
  install: {
    title: "التثبيت",
    description: "شغّل Tether.ai بأمر uvx واحد، أو ثبّته بـ uv أو pipx، أو شغّله بـ Docker Compose.",
  },
  "first-run": {
    title: "التشغيل الأول",
    description: "أنشئ حساب المدير برمز الإعداد المستخدم مرة واحدة، ثم سمِّ الملفات الشخصية التي وجدها Tether.ai.",
  },
  tour: {
    title: "جولة في الشاشات",
    description: "شاشات Tether.ai: المحادثات والعارض والبحث والمهارات وخوادم MCP والحسابات والسجل والإعدادات.",
  },
  "find-sessions": {
    title: "ابحث عن محادثات",
    description: "صفِّ قائمة المحادثات وابحث في كل رسالة لكل وكيل برمجة، بعبارات حرفية ومرشِّحات.",
  },
  "read-sessions": {
    title: "اقرأ محادثة",
    description: "عارض واحد لكل الوكلاء: استدعاءات الأدوات والتفكير والصور والفروع، مع الاستئناف والتصدير.",
  },
  "move-sessions": {
    title: "انقل محادثة",
    description: "أرسل محادثة إلى وكيل أو حساب آخر، كاملة أو في ملخص تسليم قصير، وتابعها هناك.",
  },
  "prune-and-fork": {
    title: "التقليم والتفريع",
    description: "احذف مخرجات الأدوات الطويلة من محادثة واحفظ نسخة نظيفة، وتبقى الأصلية كما كانت.",
  },
  "share-sessions": {
    title: "شارك محادثة",
    description: "سلّم محادثة لزميل في ملف ⁦.tether⁩ واحد مع إخفاء الأسرار، وافتح ما يصلك من ملفات.",
  },
  skills: {
    title: "المهارات",
    description: "اعرف أي وكيل لديه أي مهارة، واكتشف النسخ المختلفة. قسم تجريبي للقراءة فقط حاليًا.",
  },
  "mcp-servers": {
    title: "خوادم MCP",
    description: "قارن خوادم MCP بين وكلائك، مع إخفاء الأسرار. قسم تجريبي للقراءة فقط حاليًا.",
  },
  accounts: {
    title: "الملفات الشخصية والحسابات",
    description: "كيف يجد Tether.ai الملفات الشخصية والحسابات لوكلائك، وكيف تسمّيها.",
  },
  undo: {
    title: "التراجع والاستعادة",
    description: "تراجع عن أي تغيير أجراه Tether.ai، واستعد المحادثات المحذوفة ما دامت لقطاتها محفوظة.",
  },
  docker: {
    title: "التشغيل بـ Docker",
    description: "شرح ملف Compose النموذجي: نقاط الربط وملكية الملفات والمسارات والسماح بالتغييرات.",
  },
  "sign-in": {
    title: "تسجيل الدخول والشبكة",
    description: "حساب المدير، ومدة بقاء تسجيل الدخول، ونسيان كلمة المرور، والوصول من جهاز آخر.",
  },
  agents: {
    title: "كل الوكلاء",
    description: "وكلاء البرمجة التسعة الذين يعمل معهم Tether.ai، والمجلد الذي يحتفظ فيه كل منهم ببياناته.",
  },
  "agent-claude": agentText("Claude"),
  "agent-codex": agentText("Codex"),
  "agent-cursor": agentText("Cursor"),
  "agent-cursor-cli": agentText("Cursor CLI"),
  "agent-opencode": agentText("OpenCode"),
  "agent-antigravity": agentText("Antigravity"),
  "agent-antigravity-cli": agentText("Antigravity CLI"),
  "agent-copilot-cli": agentText("Copilot CLI"),
  "agent-copilot": agentText("Copilot"),
  "safe-changes": {
    title: "التغييرات الآمنة",
    description: "كيف يُخطَّط كل تغيير ويُفحص ويُنسخ ويُكتب ويُقرأ من جديد، فيمكن التراجع عنه دائمًا.",
  },
  "one-format": {
    title: "صيغة واحدة لكل وكيل",
    description: "لماذا تُقرأ المحادثات من وكلاء مختلفين وتُبحث وتُنقل بالطريقة نفسها في Tether.ai.",
  },
  "the-index": {
    title: "الفهرس",
    description: "فهرس البحث ذاكرة مؤقتة تتبع ملفاتك: ما تُبقيه إعادة البناء، وما يُحفظ في مكان آخر.",
  },
  cli: {
    title: "الأوامر",
    description: "كل أوامر tether: الخادم والمحادثات والمهارات وخوادم MCP والحسابات والسجل ورموز الخروج.",
  },
  configuration: {
    title: "الإعدادات",
    description: "ملف الإعدادات config.toml ومتغيرات البيئة التي يقرؤها Tether.ai، مع قيمها الافتراضية.",
  },
  "data-folder": {
    title: "مجلد البيانات",
    description: "ما يحتفظ به Tether.ai في ⁦~/.tether⁩، وما يمكن حذفه بأمان، وكيف تنسخه احتياطيًا.",
  },
  "tether-file": {
    title: "صيغة ⁦.tether⁩",
    description: "ما داخل حزمة المحادثة المشاركة: بيانها والمحادثة والصور والفحوص عند الفتح.",
  },
  uir: {
    title: "صيغة المحادثة",
    description: "الصيغة المحايدة للمحادثة وراء التصدير والنقل: المحادثات والرسائل والكتل والقواعد.",
  },
  faq: {
    title: "أسئلة وأجوبة",
    description: "إجابات قصيرة عن الخصوصية والأمان وكلمات المرور والمحادثات المفقودة والحسابات وDocker وتقارير الأخطاء.",
  },
};
