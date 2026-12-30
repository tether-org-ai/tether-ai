// The words of each agent's page in Arabic. The folders, names and commands in content/agents.ts are the same in both
// languages, so only the sentences are here.

export type AgentText = {
  about: string;
  reads: string[];
  changes: string[];
  limits: string[];
};

const skillsAndServers = "انسخ المهارات وخوادم MCP واحذفها من الطرفية (تجريبي)";

const writes = [
  "احذف المحادثات وقلّمها وفرِّعها وعدّلها، ولكل منها لقطة يمكن التراجع إليها",
  "أرسل محادثة إلى وكيل آخر، أو استقبل واحدة",
  skillsAndServers,
];

const deleteAndRename = ["احذف المحادثات وأعد تسميتها، ولكل منها لقطة يمكن التراجع إليها", skillsAndServers];

export const agentsAr: Record<string, AgentText> = {
  claude: {
    about: "Claude Code وClaude Desktop، يظهران وكيلًا واحدًا لأنهما يتشاركان مجموعة واحدة من سجلات المحادثات.",
    reads: [
      "سجلات Claude Code، ملف لكل محادثة، من سطر الأوامر وتطبيق سطح المكتب وVS Code",
      "قائمة محادثات Claude Desktop: العناوين والحسابات والمحادثات المؤرشفة",
      "المهارات، وخوادم MCP من .claude.json و.mcp.json وclaude_desktop_config.json",
      "بريد الحساب المسجَّل دخوله واسمه، حيث يدوّنهما Claude Code في .claude.json",
    ],
    changes: [...writes, "انقل محادثة أو انسخها بين حسابات Claude Desktop"],
    limits: [
      "كتل التفكير الموقَّعة لا يمكن نقلها إلى وكيل آخر",
      "سطر الأوامر وتطبيق سطح المكتب يسجّلان الدخول كلٌّ على حدة",
      "محادثات Claude.ai على الويب بلا ملفات محلية، فلا تظهر",
    ],
  },
  codex: {
    about: "Codex في سطر الأوامر وتطبيق ChatGPT لسطح المكتب، ويتشاركان مجلدًا واحدًا.",
    reads: [
      "ملفات المحادثات من سطر الأوامر وتطبيق سطح المكتب، ومنها ما ضغطه Codex",
      "المهارات من .codex/skills ومن .agents/skills في المشروع",
      "خوادم MCP من config.toml",
      "بريد الحساب المسجَّل دخوله واسمه",
    ],
    changes: writes,
    limits: [
      "يشغّل Codex خوادم MCP المحلية (stdio) فقط، فلا يمكن نسخ الخوادم البعيدة إليه",
      "محادثات ChatGPT السحابية بلا ملف محلي، فلا تظهر",
    ],
  },
  cursor: {
    about: "محرر Cursor.",
    reads: ["قائمة المحادثات ورسائلها من قواعد بيانات Cursor", "المهارات من .cursor/skills", "خوادم MCP من .cursor/mcp.json"],
    changes: [skillsAndServers],
    limits: [
      "المحادثات للقراءة فقط: سلّم إحداها إلى وكيل آخر لتتابعها هناك",
      "تخزين رسائل Cursor موثَّق جزئيًا فقط: المحادثة التي لا يمكن قراءتها تُعرض بعنوانها وتواريخها، مع علامة أنها غير مدعومة بعد",
      "تُعاد المحادثات إلى الفتح داخل Cursor، ولا يوجد أمر لاستئنافها",
    ],
  },
  "cursor-cli": {
    about: "الأمر agent (Grok Build). محادثاته وتسجيل دخوله منفصلان عن محرر Cursor.",
    reads: ["قاعدة بيانات واحدة لكل محادثة", "المهارات وخوادم MCP، وهي مشتركة مع Cursor"],
    changes: writes,
    limits: [
      "محادثات محرر Cursor لا تظهر في سطر الأوامر، والعكس صحيح",
      "أي تغيير في مهارة أو خادم MCP يسري أيضًا على Cursor، لأنه يقرأ الملفات نفسها",
    ],
  },
  opencode: {
    about: "OpenCode في سطر الأوامر وتطبيق سطح المكتب، ويتشاركان قاعدة بيانات واحدة.",
    reads: ["المحادثات والرسائل من قاعدة البيانات المشتركة", "خوادم MCP والمهارات من إعداداته"],
    changes: writes,
    limits: ["تُقرأ جداول المحادثات فقط من قاعدة البيانات", "قد يغيّر كل إصدار من OpenCode قاعدة البيانات"],
  },
  antigravity: {
    about: "تطبيق Antigravity لسطح المكتب.",
    reads: ["المحادثات وسجلاتها", "المهارات وخوادم MCP من .gemini/config"],
    changes: deleteAndRename,
    limits: [
      "يمكن إرسال محادثة أو تسليمها إلى وكيل آخر، ولا يمكن إرسال محادثة إلى هنا",
      "المحادثة التي بلا سجل تُعرض مع علامة أنها غير مدعومة بعد",
      "يتشارك تطبيق سطح المكتب وسطر الأوامر المهارات وخوادم MCP وحساب Google واحدًا",
      "تُعاد المحادثات إلى الفتح داخل Antigravity، ولا يوجد أمر لاستئنافها",
    ],
  },
  "antigravity-cli": {
    about: "سطر الأوامر agy.",
    reads: ["المحادثات وسجلاتها", "المهارات وخوادم MCP من .gemini/config"],
    changes: deleteAndRename,
    limits: [
      "يمكن إرسال محادثة أو تسليمها إلى وكيل آخر، ولا يمكن إرسال محادثة إلى هنا",
      "المحادثة التي بلا سجل تُعرض مع علامة أنها غير مدعومة بعد",
      "يتشارك تطبيق سطح المكتب وسطر الأوامر المهارات وخوادم MCP وحساب Google واحدًا",
      "محادثات سطح المكتب مخزن منفصل عن مخزن سطر الأوامر",
    ],
  },
  "copilot-cli": {
    about: "الأمر copilot وتطبيق GitHub Copilot ومضيف الوكيل في VS Code، وتتشارك كلها مجلدًا واحدًا.",
    reads: [
      "سجل أحداث كل محادثة وتفاصيلها",
      "المهارات من .copilot/skills ومن .github/skills في المشروع",
      "خوادم MCP من mcp-config.json",
    ],
    changes: writes,
    limits: [
      "تزامن GitHub المحادثات مع حسابك افتراضيًا: يقرأ Tether.ai النسخة الموجودة على جهازك ويغيّرها فقط",
    ],
  },
  copilot: {
    about: "Copilot Chat داخل VS Code.",
    reads: ["المحادثات التي يحفظها VS Code، بمجلد مفتوح وبدونه", "خوادم MCP من mcp.json"],
    changes: writes,
    limits: [
      "تُعاد المحادثات إلى الفتح من سجل الدردشة في VS Code، ولا يوجد أمر لاستئنافها",
      "منفصل عن Copilot CLI، الذي يحتفظ بمحادثاته الخاصة",
    ],
  },
};
