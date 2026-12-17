// Each agent's facts, written once: the home band, the docs home table and the agent pages read them.

export type LogoId = "claude" | "codex" | "cursor" | "opencode" | "antigravity" | "copilot";

export type Agent = {
  slug: string;
  name: string;
  logo: LogoId;
  folders: { linux: string[]; macos: string[]; windows: string[] };
  reads: string[];
  changes: string[];
  resume?: string;
  limits: string[];
};

const agent = (slug: string, name: string, logo: LogoId): Agent => ({
  slug,
  name,
  logo,
  folders: { linux: [], macos: [], windows: [] },
  reads: [],
  changes: [],
  limits: [],
});

export const agents: readonly Agent[] = [
  agent("claude", "Claude", "claude"),
  agent("codex", "Codex", "codex"),
  agent("cursor", "Cursor", "cursor"),
  agent("cursor-cli", "Cursor CLI", "cursor"),
  agent("opencode", "OpenCode", "opencode"),
  agent("antigravity", "Antigravity", "antigravity"),
  agent("antigravity-cli", "Antigravity CLI", "antigravity"),
  agent("copilot-cli", "Copilot CLI", "copilot"),
  agent("copilot", "Copilot", "copilot"),
];
