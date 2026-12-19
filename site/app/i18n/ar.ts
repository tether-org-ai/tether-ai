import type { Messages } from "./messages";

// Modern Standard Arabic. Product, agent and file names, commands and addresses stay in Latin letters, as they are on screen.
export const ar: Messages = {
  skip: "انتقل إلى المحتوى",
  header: {
    homeLabel: "الصفحة الرئيسية لـ Tether.ai",
    features: "المزايا",
    install: "التثبيت",
    privacy: "الخصوصية",
    docs: "التوثيق",
    changelog: "سجل التغييرات",
    menu: "القائمة",
    mainNav: "الرئيسية",
    github: "GitHub",
    stars: (count) => (count === 1 ? "نجمة واحدة" : count === 2 ? "نجمتان" : count <= 10 ? `${count} نجوم` : `${count} نجمة`),
  },
  theme: { toDark: "التبديل إلى السمة الداكنة", toLight: "التبديل إلى السمة الفاتحة" },
  language: { other: "English", otherLang: "en" },
  footer: {
    tagline: "مكان واحد لمحادثات وكلاء البرمجة ومهاراتهم وخوادم MCP، على جهازك.",
    product: "المنتج",
    docs: "التوثيق",
    project: "المشروع",
    gettingStarted: "البدء",
    guides: "الأدلة",
    reference: "المرجع",
    contributing: "المساهمة",
    security: "الأمان",
    license: "رخصة MIT",
    disclaimer:
      "Tether.ai مشروع مستقل، وليس تابعًا لـ Anthropic أو OpenAI أو Anysphere أو Google أو GitHub أو Microsoft أو مشروع OpenCode، ولا تدعمه هذه الجهات. تُستخدم أسماؤها وشعاراتها لتعريف الوكلاء الذين يعمل معهم Tether.ai. أيقونة الشرارة في عنوان الصفحة الرئيسية من تصميم emiliolonardo_design، من Noun Project.",
  },
  notFound: {
    title: "الصفحة غير موجودة | Tether.ai",
    description: "ليس لهذا العنوان صفحة في موقع Tether.ai.",
    heading: "هذه الصفحة غير موجودة",
    home: "اذهب إلى الصفحة الرئيسية",
    or: "أو",
    docs: "اقرأ التوثيق",
  },
  meta: {
    home: {
      title: "Tether.ai",
      description: "مكان واحد على جهازك لمحادثات كل وكلاء البرمجة الذين تستخدمهم ومهاراتهم وخوادم MCP.",
    },
    privacy: {
      title: "الخصوصية",
      description: "ما يقرؤه Tether.ai على جهازك، والملفات التي لا يفتحها أبدًا، وما يرسله: لا شيء، إلا إذا طلبت أنت.",
    },
  },
  hero: {
    srTitle: "إدارة المحادثات وخوادم MCP والمهارات للوكيل الذي تفضّله في مكان واحد",
    lead: "إدارة",
    words: ["المحادثات", "خوادم MCP", "المهارات"],
    line2: "للوكيل الذي تفضّله",
    line3: "في مكان واحد",
    description:
      "يجمع Tether.ai محادثات كل وكيل برمجة ومهاراته وخوادم MCP في تطبيق واحد. ابحث فيها وشاركها وانقلها بين الوكلاء بنقرة واحدة.",
    install: "التثبيت",
    docs: "اقرأ التوثيق",
    github: "افتح على GitHub",
    license: { before: "مفتوح المصدر برخصة ", link: "MIT", after: ". يعمل على Linux وmacOS وWindows." },
    screenAlt:
      "شاشة المحادثات في Tether.ai: 1,476 محادثة من 9 وكلاء في جدول واحد، مع وكيل كل محادثة وحسابها ومشروعها وعدد رموزها وآخر تحديث لها",
    screenCaption: "كل محادثة على جهازك في قائمة واحدة، أيًّا كان الوكيل أو الحساب الذي جاءت منه.",
  },
  band: "يعمل مع أشهر وكلاء البرمجة",
  features: "ما الذي يفعله Tether.ai",
  notRunning: {
    title: "لا يشغّل وكلاءك",
    body: "Tether.ai ليس مكانًا آخر لتشغيل الوكلاء أو محادثتهم. إنه يدير ما يتركونه على جهازك: المحادثات والمهارات وخوادم MCP والحسابات. واصل استخدام Claude Code وCodex وDesktop تمامًا كما تفعل اليوم.",
    points: [
      ["يعمل على ملفاتهم نفسها", "لا يقف أمام شيء ولا يستبدل شيئًا."],
      ["كل الوكلاء في مكان واحد", "ابحث في محادثات كل وكلائك ومهاراتهم وخوادم MCP وأدرها معًا."],
      ["آمن افتراضيًا", "كل تغيير يُعرض عليك أولًا، وتُحفظ نسخة قبله، ويمكن التراجع عنه."],
    ],
  },
  stations: {
    search: {
      title: "ابحث عن أي محادثة",
      body: "ابحث في رسائل كل وكيل وكل حساب من مربع واحد. ضيّق النتائج حسب الوكيل أو المشروع أو التاريخ، ثم افتح الرسالة المطابقة بعينها.",
    },
    read: {
      title: "اقرأها كلها بالطريقة نفسها",
      body: "كل وكيل يخزّن محادثاته بطريقته. يفتحها Tether.ai في عارض واحد، فتبدو الأسئلة والأجوبة والأوامر والصور متشابهة أيًّا كان الوكيل الذي كتبها.",
    },
    move: {
      title: "أكمل في وكيل آخر",
      body: "ابدأ في Claude وأنهِ في Codex. انقل محادثة إلى وكيل أو حساب آخر وتابع من حيث توقفت. تبقى المحادثة الأصلية كما هي.",
    },
    sync: {
      title: "أبقِ المهارات وخوادم MCP متطابقة",
      body: "اعرف أي وكيل لديه أي مهارة وأي خادم MCP، وأيها ناقص أو مختلف. انسخ أيًّا منها إلى وكيل آخر بنقرة واحدة.",
    },
    share: {
      title: "شارك محادثة مع زميل",
      body: "صدّر المحادثة في ملف ⁦.tether⁩ واحد مع إخفاء أسرارها. يفتحه زميلك في Claude أو Codex أو أي وكيل يستخدمه.",
    },
    undo: {
      title: "تراجع عن أي تغيير",
      body: "يحفظ Tether.ai نسخة من كل ملف قبل أن يغيّره، ويبقيها 30 يومًا. يمكن التراجع عن كل نقل وتعديل وحذف من صفحة History.",
    },
  },
  privacyBand: {
    title: "لا شيء يغادر جهازك",
    body: "يبقى الخيط على حاسوبك. يقرأ Tether.ai الملفات التي يحتفظ بها وكلاؤك أصلًا، ويعمل على جهازك ويُفتح في متصفحك. الاستثناء الوحيد هو ملخص تسليم تطلب أنت أن يكتبه نموذج.",
    points: [
      ["لا سحابة ولا تتبّع", "لا حساب لدينا ولا تحليلات. الخطوط والأيقونات مضمّنة في التطبيق، فلا يرسل أي طلب إلى أي موقع آخر."],
      ["بيانات الدخول تبقى مغلقة", "ملفات تسجيل الدخول والرموز في قائمة لا يفتحها التطبيق أبدًا. وتُخفى الأسرار في المحادثة المشاركة قبل كتابة الملف."],
      ["لقطة قبل كل تغيير", "تُخطَّط كل كتابة وتُعرض عليك وتُحفظ نسخة قبلها ويُتحقق منها بعدها. وإذا بدا أي شيء خاطئًا فإنها تتراجع من تلقاء نفسها."],
    ],
  },
  landing: {
    title: "ويصل حيث تحتاجه",
    body: "ابدأ بالدليل ثم اختر الوكلاء الذين تستخدمهم. لكل ميزة صفحتها، مع الملفات الدقيقة التي تقرؤها وتكتبها.",
    docs: "اقرأ التوثيق",
    github: "افتح على GitHub",
  },
  install: {
    title: "ثبّت Tether.ai",
    description: "أمر واحد يشغّله على جهازك ويفتحه في متصفحك.",
    method: "طريقة التثبيت",
    system: "نظامك",
    license: {
      before: "مجاني ومفتوح المصدر برخصة ",
      link: "MIT",
      middle: ". تجد طرقًا أخرى للتثبيت وما تفعله بعد ذلك في ",
      guide: "دليل التثبيت",
      after: ".",
    },
    titles: {
      "Install uv, once": "ثبّت uv، مرة واحدة",
      "Start Tether.ai": "شغّل Tether.ai",
      "Download the Compose file": "نزّل ملف Compose",
      "Start it as your own user": "شغّله بحسابك أنت",
      "Read the setup link": "اقرأ رابط الإعداد",
      "Start it": "شغّله",
    },
    notes: {
      "Skip this if you already have uv.": "تجاوز هذه الخطوة إن كان uv مثبتًا لديك.",
      "Run it in PowerShell. Skip it if you already have uv.": "نفّذه في PowerShell. وتجاوزه إن كان uv مثبتًا لديك.",
      "Your browser opens on http://127.0.0.1:8765. Create the admin account there.":
        "يفتح متصفحك على http://127.0.0.1:8765. أنشئ حساب المسؤول هناك.",
      "Remove from the file the mounts of agents you do not use.": "احذف من الملف مسارات الوكلاء الذين لا تستخدمهم.",
      "For Claude Desktop, use the macOS line in the file instead of the Linux one.":
        "لتطبيق Claude Desktop استخدم في الملف سطر macOS بدل سطر Linux.",
      "Open http://127.0.0.1:8765 with the one-time code from the log.": "افتح http://127.0.0.1:8765 بالرمز المؤقت الظاهر في السجل.",
      "Run it in PowerShell, with Docker Desktop running. Remove from the file the mounts of agents you do not use.":
        "نفّذه في PowerShell وDocker Desktop يعمل. واحذف من الملف مسارات الوكلاء الذين لا تستخدمهم.",
    },
  },
  docs: {
    nav: "التوثيق",
    menu: "قائمة التوثيق",
    close: "إغلاق",
    search: "بحث",
    searchTitle: "ابحث في التوثيق",
    results: "النتائج",
    searchDev: "يعمل البحث في الموقع المبني. شغّل pnpm build أولًا.",
    searchFailed: "تعذّر تحميل البحث. تحقق من اتصالك وحاول مرة أخرى.",
    resultCount: (count) => (count === 1 ? "نتيجة واحدة" : count === 2 ? "نتيجتان" : count <= 10 ? `${count} نتائج` : `${count} نتيجة`),
    noResults: (term) => `لا نتائج عن «${term}»`,
    onThisPage: "في هذه الصفحة",
    prevNext: "السابق والتالي",
    previous: "السابق: ",
    next: "التالي: ",
    edit: "عدّل هذه الصفحة على GitHub",
    note: "ملاحظة",
    scrollable: (label) => `${label}، قابل للتمرير`,
    openFull: "افتح بالحجم الكامل",
    screenshot: "لقطة شاشة",
    copy: "انسخ",
    copied: "تم النسخ",
    copyFailed: "تعذّر النسخ",
    sections: {
      start: "البدء",
      guides: "الأدلة",
      agents: "الوكلاء",
      concepts: "المفاهيم",
      reference: "المرجع",
      contributing: "المساهمة (بالإنجليزية)",
    },
  },
  faq: {
    title: "أسئلة يطرحها الناس",
    more: "مزيد من الإجابات في التوثيق",
    t3: [
      "هل يفعل الشيء نفسه الذي يفعله T3 Code؟",
      "لا. T3 Code واجهة أمامية لتشغيل الوكلاء. أما Tether.ai فلا يشغّل الوكلاء، بل يدير المحادثات والمهارات وخوادم MCP والحسابات التي يتركونها على جهازك. فالأداتان تؤديان عملين مختلفين، ويمكن استخدامهما معًا.",
    ],
    agents: {
      question: "مع أي الوكلاء يعمل؟",
      answer: (names) =>
        `يعمل اليوم مع ${names.slice(0, -1).join("، ")} و${names.at(-1)}. وتظهر محادثاتهم ومهاراتهم وخوادم MCP معًا.`,
    },
    leave: [
      "هل يغادر شيء جهازي؟",
      "لا. يقرأ Tether.ai ملفات موجودة أصلًا على حاسوبك، ولا يجمع أي تحليلات، ولا يحمّل شيئًا من الإنترنت. الاستثناء الوحيد هو ملخص تسليم تطلب من نموذج أن يكتبه، وهو يسألك أولًا.",
    ],
    cost: ["هل يكلّف شيئًا؟", "لا. هو مفتوح المصدر برخصة MIT، ويعمل على جهازك، ولا يحتاج إلى حساب لدينا."],
  },
};
