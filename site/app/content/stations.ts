export type StationKind = "search" | "read" | "move" | "sync" | "share" | "undo";

export type Station = {
  kind: StationKind;
  title: string;
  body: string;
  /** The app flags the feature as a beta. */
  beta?: true;
};

export const stations: readonly Station[] = [
  {
    kind: "move",
    title: "Continue a session in another agent",
    body: "Start in Claude, finish in Codex. Move a session to another agent or account and pick up where you left off. The original stays untouched.",
  },
  {
    kind: "share",
    title: "Send a session to your teammate with one click",
    body: "Export the session as one .tether file. Your teammate imports it into Claude, Codex or whichever agent they use. That's it.",
  },
  {
    kind: "search",
    title: "Find any conversation",
    body: "Search the messages of every agent and account in one box. Narrow by agent, project or date, then open the exact message that matched.",
  },
  {
    kind: "read",
    title: "Read them all the same way",
    body: "Every agent stores sessions in its own way. Tether.ai opens them in one viewer, so questions, answers, commands and images look the same whichever agent wrote them.",
  },
  {
    kind: "sync",
    title: "Compare skills and MCP servers",
    body: "See which agent has which skill and MCP server, and which are missing or different. Read-only for now, except for a sync group, which keeps the ones you choose the same everywhere.",
    beta: true,
  },
  {
    kind: "undo",
    title: "Undo any change",
    body: "Tether.ai saves a copy of each file before it changes it, and keeps the copy for 30 days. Every move, edit and delete can be undone from History.",
  },
];
