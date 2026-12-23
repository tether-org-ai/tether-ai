// Each agent's facts, written once: the home band, the docs home table and the agent pages read them.
// The folders come from docs/formats (inspected on Linux). Windows folders, and macOS ones other than Claude
// Desktop's, are the usual locations of each app and are still to be checked on a real install.

export type LogoId = "claude" | "codex" | "cursor" | "opencode" | "antigravity" | "copilot";

export type Agent = {
  slug: string;
  name: string;
  logo: LogoId;
  /** What it is, in one sentence. */
  about: string;
  folders: { linux: string[]; macos: string[]; windows: string[] };
  reads: string[];
  changes: string[];
  neverOpens: string[];
  resume?: string;
  limits: string[];
};

const home = (...names: string[]) => names.map((name) => `~/${name}`);
const profile = (...names: string[]) => names.map((name) => `%USERPROFILE%\\${name.replaceAll("/", "\\")}`);

/** The same folders under the home directory on all three systems. */
const inHome = (...names: string[]) => ({ linux: home(...names), macos: home(...names), windows: profile(...names) });

const writes = [
  "Delete, prune, fork and edit sessions, each with a snapshot you can undo",
  "Send a session to another agent, or receive one",
  "Copy and delete skills and MCP servers, from the terminal (beta)",
];

export const agents: readonly Agent[] = [
  {
    slug: "claude",
    name: "Claude",
    logo: "claude",
    about: "Claude Code and Claude Desktop, shown as one agent because they share one set of transcripts.",
    folders: {
      linux: home(".claude/", ".config/Claude/"),
      macos: home(".claude/", "Library/Application Support/Claude/"),
      windows: [...profile(".claude/"), "%APPDATA%\\Claude\\"],
    },
    reads: [
      "Claude Code transcripts, one file per session, from the CLI, the desktop app and VS Code",
      "Claude Desktop's session list: titles, accounts and archived sessions",
      "Skills, and MCP servers from .claude.json, .mcp.json and claude_desktop_config.json",
      "The signed-in account's email and name, where Claude Code records them in .claude.json",
    ],
    changes: [...writes, "Move or copy a session between Claude Desktop accounts"],
    neverOpens: [
      ".credentials.json",
      "The desktop app's config.json, which holds sign-in tokens",
      "Cookies and browser storage",
    ],
    resume: "claude --resume <id>",
    limits: [
      "Signed thinking blocks cannot be carried to another agent",
      "The CLI and the desktop app sign in separately",
      "Claude.ai web chats have no local files, so they are not shown",
    ],
  },
  {
    slug: "codex",
    name: "Codex",
    logo: "codex",
    about: "The Codex CLI and the ChatGPT desktop app, which share one folder.",
    folders: inHome(".codex/"),
    reads: [
      "Session files from the CLI and the desktop app",
      "Skills from .codex/skills and a project's .agents/skills",
      "MCP servers from config.toml",
    ],
    changes: writes,
    neverOpens: [
      "auth.json",
      "Cookies and browser storage of the desktop app",
    ],
    resume: "codex resume <id>",
    limits: [
      "The account name is kept only with the login, so you name the profile yourself",
      "Codex runs only local (stdio) MCP servers, so remote servers cannot be copied to it",
      "ChatGPT cloud threads have no local file, so they are not shown",
    ],
  },
  {
    slug: "cursor",
    name: "Cursor",
    logo: "cursor",
    about: "The Cursor editor.",
    folders: {
      linux: home(".config/Cursor/User/", ".cursor/"),
      macos: home("Library/Application Support/Cursor/User/", ".cursor/"),
      windows: ["%APPDATA%\\Cursor\\User\\", ...profile(".cursor/")],
    },
    reads: [
      "The chat list and messages from Cursor's databases",
      "Skills from .cursor/skills",
      "MCP servers from .cursor/mcp.json",
    ],
    changes: writes,
    neverOpens: [
      "Sign-in tokens kept in Cursor's database",
      "The keys that encrypt stored chats are never exported",
      "MCP sign-in tokens, cookies and browser storage",
    ],
    limits: [
      "Cursor's message storage is only partly documented: a chat that cannot be read is listed with its title and dates, marked as not supported yet",
      "Sessions are reopened inside Cursor; there is no command to resume them",
    ],
  },
  {
    slug: "cursor-cli",
    name: "Cursor CLI",
    logo: "cursor",
    about: "The agent command (Grok Build). Its sessions and login are separate from the Cursor editor's.",
    folders: inHome(".grok/agent-host/sessions/", ".cursor/"),
    reads: [
      "One database per session",
      "Skills and MCP servers, shared with Cursor",
    ],
    changes: writes,
    neverOpens: [
      ".grok/auth.json",
      "MCP sign-in tokens",
    ],
    resume: "agent --resume <id>",
    limits: [
      "Chats from the Cursor editor do not appear in the command line, and the other way round",
      "A change to a skill or MCP server also applies to Cursor, which reads the same files",
    ],
  },
  {
    slug: "opencode",
    name: "OpenCode",
    logo: "opencode",
    about: "The OpenCode CLI and desktop app, which share one database.",
    folders: inHome(".local/share/opencode/", ".config/opencode/"),
    reads: [
      "Sessions and messages from the shared database",
      "MCP servers and skills from its configuration",
    ],
    changes: writes,
    neverOpens: [
      "Stored provider keys, which share the database with your sessions",
      "service.json, which holds the local service password",
      "Cookies and browser storage of the desktop app",
    ],
    resume: "opencode --session <id>",
    limits: [
      "Only the session tables of the database are read",
      "Each release of OpenCode can change the database",
    ],
  },
  {
    slug: "antigravity",
    name: "Antigravity",
    logo: "antigravity",
    about: "The Antigravity desktop app.",
    folders: inHome(".gemini/antigravity/", ".gemini/config/"),
    reads: [
      "Conversations and their transcripts",
      "Skills and MCP servers from .gemini/config",
    ],
    changes: writes,
    neverOpens: [
      "The Google sign-in kept in your system keyring",
      "Cookies, browser storage and files that hold session tokens",
      "plugin-secrets.json",
    ],
    limits: [
      "A conversation without a transcript is listed, marked as not supported yet",
      "The desktop app and the command line share skills, MCP servers and one Google account",
      "Sessions are reopened inside Antigravity; there is no command to resume them",
    ],
  },
  {
    slug: "antigravity-cli",
    name: "Antigravity CLI",
    logo: "antigravity",
    about: "The agy command line.",
    folders: inHome(".gemini/antigravity-cli/", ".gemini/config/"),
    reads: [
      "Conversations and their transcripts",
      "Skills and MCP servers from .gemini/config",
    ],
    changes: writes,
    neverOpens: [
      "The Google sign-in kept in your system keyring",
      "Cookies, browser storage and files that hold session tokens",
      "plugin-secrets.json",
    ],
    resume: "agy --conversation <id>",
    limits: [
      "A conversation without a transcript is listed, marked as not supported yet",
      "The desktop app and the command line share skills, MCP servers and one Google account",
      "Desktop conversations are a separate store from the command line's",
    ],
  },
  {
    slug: "copilot-cli",
    name: "Copilot CLI",
    logo: "copilot",
    about: "The copilot command, the GitHub Copilot app and the VS Code agent host, which share one folder.",
    folders: inHome(".copilot/"),
    reads: [
      "Each session's event log and details",
      "Skills from .copilot/skills and a project's .github/skills",
      "MCP servers from mcp-config.json",
    ],
    changes: writes,
    neverOpens: [
      "config.json and sign-in tokens",
      "The system keyring",
      "Logs",
    ],
    resume: "copilot --resume <id>",
    limits: [
      "GitHub syncs sessions to your account by default: Tether.ai reads and changes only the copy on your machine",
    ],
  },
  {
    slug: "copilot",
    name: "Copilot",
    logo: "copilot",
    about: "Copilot Chat inside VS Code.",
    folders: {
      linux: home(".config/Code/User/"),
      macos: home("Library/Application Support/Code/User/"),
      windows: ["%APPDATA%\\Code\\User\\"],
    },
    reads: [
      "Chats saved by VS Code, with and without an open folder",
      "MCP servers from mcp.json",
    ],
    changes: writes,
    neverOpens: [
      "Sign-in tokens and the system keyring",
      "Extension storage and logs",
    ],
    limits: [
      "Chats are reopened from VS Code's chat history; there is no command to resume them",
      "Separate from Copilot CLI, which keeps its own sessions",
    ],
  },
];
