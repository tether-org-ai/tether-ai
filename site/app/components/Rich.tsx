import { agents } from "../content/agents";
import { AgentLogo } from "./AgentLogo";

// Longest names first, so "Cursor CLI" is read as one agent and not as "Cursor" followed by "CLI".
const names = [...agents].sort((a, b) => b.name.length - a.name.length);
const pattern = new RegExp(`\\b(${names.map((a) => a.name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\b`);

/** Plain text in which each agent's name is shown with its logo, as the brand rules ask. */
export function Rich({ children }: { children: string }) {
  return (
    <>
      {children.split(pattern).map((part, i) => {
        const agent = i % 2 ? names.find((a) => a.name === part) : undefined;
        if (!agent) return part;
        return (
          <span key={i} className="inline-flex items-center gap-1.5 font-medium whitespace-nowrap text-ink">
            <AgentLogo id={agent.logo} size={17} />
            {part}
          </span>
        );
      })}
    </>
  );
}
