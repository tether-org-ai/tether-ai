import { stations } from "../content/stations";
import type { Messages } from "./messages";

export const en: Messages = {
  skip: "Skip to content",
  header: {
    homeLabel: "Tether.ai home",
    features: "Features",
    install: "Install",
    privacy: "Privacy",
    docs: "Docs",
    changelog: "Changelog",
    menu: "Menu",
    mainNav: "Main",
    github: "GitHub",
    stars: (count) => (count === 1 ? "1 star" : `${count} stars`),
  },
  theme: { toDark: "Switch to dark theme", toLight: "Switch to light theme" },
  language: { other: "العربية", otherLang: "ar" },
  footer: {
    tagline: "One place for your coding agents' sessions, skills and MCP servers, on your own machine.",
    product: "Product",
    docs: "Docs",
    project: "Project",
    gettingStarted: "Getting started",
    guides: "Guides",
    reference: "Reference",
    contributing: "Contributing",
    security: "Security",
    license: "MIT license",
    disclaimer:
      "Tether.ai is an independent project, not affiliated with or endorsed by Anthropic, OpenAI, Anysphere, Google, GitHub, Microsoft or the OpenCode project. Their names and logos identify the agents Tether.ai works with. The sparkle icon in the home page title is by emiliolonardo_design, from the Noun Project.",
  },
  notFound: {
    title: "Page not found | Tether.ai",
    description: "This address has no page on the Tether.ai website.",
    heading: "This page isn't here",
    home: "Go to the home page",
    or: "or",
    docs: "read the docs",
  },
  meta: {
    home: {
      title: "Tether.ai",
      description: "One place on your own machine for the sessions, skills and MCP servers of all your coding agents.",
    },
    privacy: {
      title: "Privacy",
      description:
        "What Tether.ai reads on your machine, the files it never opens, and what it sends: nothing, unless you ask.",
    },
  },
  hero: {
    srTitle: "Manage sessions, MCPs and skills for the agent you like in one place",
    lead: "Manage",
    words: ["sessions", "MCPs", "Skills"],
    line2: "for the agent you like",
    line3: "in one place",
    description:
      "Tether.ai puts every coding agent's conversations, skills and MCP servers in one app. Search, share, and move them between agents with one click.",
    install: "Install",
    docs: "Read the docs",
    github: "View on GitHub",
    license: { before: "Open source under the ", link: "MIT license", after: ". Runs on Linux, macOS and Windows." },
    screenAlt:
      "The Tether.ai Sessions screen: 1,476 conversations from 9 agents in one table, with each conversation's agent, account, project, tokens and last update",
    screenCaption: "Every conversation on your computer in one list, whichever agent and account it came from.",
  },
  band: "Works with the most popular coding agents",
  features: "What Tether.ai does",
  notRunning: {
    title: "It doesn't run your agents",
    body: "Tether.ai isn't another place to launch or chat with agents. It manages what they leave on your computer: sessions, skills, MCP servers and accounts. Keep using Claude Code, Codex or Desktop exactly as you do today.",
    points: [
      ["Works on their own files", "It sits in front of nothing and replaces nothing."],
      ["Every agent in one place", "Search and manage the sessions, skills and MCP servers of all your agents together."],
      ["Safe by default", "Every change is shown first, saved first, and can be undone."],
    ],
  },
  stations: Object.fromEntries(stations.map((s) => [s.kind, { title: s.title, body: s.body }])) as Messages["stations"],
  privacyBand: {
    title: "Nothing leaves your machine",
    body: "The cord stays on your computer. Tether.ai reads the files your agents already keep and runs on your own machine, opening in your browser. The one exception is a handoff you choose to have a model write.",
    points: [
      ["No cloud, no tracking", "No account with us and no analytics. Fonts and icons ship inside the app, so it makes no request to any other site."],
      ["Credentials stay closed", "Login and token files are on a list the app never opens. Secrets in a shared session are masked before the file is written."],
      ["A snapshot before every change", "Each write is planned, shown to you, saved first and checked after. If anything looks wrong, it rolls back on its own."],
    ],
  },
  landing: {
    title: "It lands where you need it",
    body: "Start with the guide, then pick the agents you use. Every feature has its own page, with the exact files it reads and writes.",
    docs: "Read the docs",
    github: "View on GitHub",
  },
  install: {
    title: "Install Tether.ai",
    description: "One command starts it on your own machine and opens it in your browser.",
    method: "Install with",
    system: "Your system",
    license: {
      before: "Free and open source under the ",
      link: "MIT license",
      middle: ". More ways to install, and what to do next, are in the ",
      guide: "install guide",
      after: ".",
    },
    titles: {},
    notes: {},
  },
  faq: {
    title: "Questions people ask",
    more: "More answers in the docs",
    t3: [
      "Does it do the same thing as T3 Code?",
      "No. T3 Code is a front end for running agents. Tether.ai doesn't run agents: it manages the sessions, skills, MCP servers and accounts they leave on your computer. The two do different jobs and can be used together.",
    ],
    agents: {
      question: "Which agents does it work with?",
      answer: (names) =>
        `Today it works with ${names.slice(0, -1).join(", ")} and ${names.at(-1)}. Their sessions, skills and MCP servers appear together.`,
    },
    leave: [
      "Does anything leave my machine?",
      "No. Tether.ai reads files that are already on your computer, has no analytics and loads nothing from the internet. The one exception is a handoff you ask a model to write, and it asks first.",
    ],
    cost: [
      "Does it cost anything?",
      "No. It is open source under the MIT license, runs on your own machine and needs no account with us.",
    ],
  },
};
