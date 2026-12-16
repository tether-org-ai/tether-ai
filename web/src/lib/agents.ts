/** How an agent's id is shown to people. The API also sends `agent_name`; this is for places that only have the id. */
export const AGENT_NAME: Readonly<Record<string, string>> = {
  claude: "Claude",
  codex: "Codex",
  opencode: "OpenCode",
  cursor: "Cursor",
  "cursor-cli": "Cursor CLI",
  antigravity: "Antigravity",
  "antigravity-cli": "Antigravity CLI",
  "copilot-cli": "Copilot CLI",
  copilot: "Copilot",
};

export function agentName(agent: string): string {
  return AGENT_NAME[agent] ?? agent;
}
