export type Station = {
  kind: "search" | "read" | "move" | "sync" | "share" | "undo";
  title: string;
  body: string;
};

export const stations: readonly Station[] = [
  {
    kind: "search",
    title: "Find it in every agent",
    body: "One search runs across all your agents, accounts and projects at once. Filter by agent, folder or date, and jump straight to the message that matched.",
  },
  {
    kind: "read",
    title: "Read every agent the same way",
    body: "Each agent keeps its history in its own format. Tether.ai shows them all in one viewer, with tool calls, thinking and images in their place.",
  },
  {
    kind: "move",
    title: "Move it to another agent",
    body: "Send a session from Claude Code to Codex, or to another account, and resume it there with its context intact. The original stays where it was.",
  },
  {
    kind: "sync",
    title: "Keep skills and MCP servers in sync",
    body: "A matrix shows which agent has which skill and MCP server, what differs and what is missing. Copy one across in a click.",
  },
  {
    kind: "share",
    title: "Hand it to a teammate",
    body: "Export a session as a single .tether file, with secrets masked. Your teammate opens it in the agent they use.",
  },
  {
    kind: "undo",
    title: "Take any change back",
    body: "Every move, edit and delete is listed with an Undo button. Tether.ai keeps a snapshot of each file it touches until you no longer need it.",
  },
];
