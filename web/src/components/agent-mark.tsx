import claude from "../assets/agents/claude.svg";
import antigravity from "../assets/agents/antigravity.svg";
import codexDark from "../assets/agents/codex-on-dark.svg";
import codexLight from "../assets/agents/codex-on-light.svg";
import copilotDark from "../assets/agents/copilot-on-dark.svg";
import copilotLight from "../assets/agents/copilot-on-light.svg";
import cursorDark from "../assets/agents/cursor-on-dark.svg";
import cursorLight from "../assets/agents/cursor-on-light.svg";
import opencode from "../assets/agents/opencode.svg";
import { cn } from "../lib/cn";

/** `light` is the version for a light surface, `dark` for a dark one (the side rail); a mark with one version has no `dark`. */
const MARKS: Readonly<Record<string, { light: string; dark?: string; chip?: boolean }>> = {
  claude: { light: claude },
  codex: { light: codexLight, dark: codexDark },
  opencode: { light: opencode, chip: true },
  cursor: { light: cursorLight, dark: cursorDark },
  "cursor-cli": { light: cursorLight, dark: cursorDark },
  antigravity: { light: antigravity },
  "antigravity-cli": { light: antigravity },
  copilot: { light: copilotLight, dark: copilotDark },
  "copilot-cli": { light: copilotLight, dark: copilotDark },
};

/**
 * An agent's mark from `docs/design/brand/`, in the version that suits the surface: `onDark` is for the side rail and
 * dark panels, where Codex, Cursor and Copilot use their white marks. It is decoration: the name next to it says which
 * agent it is, so it has no text of its own. An agent without a mark shows nothing.
 */
export function AgentMark({
  agent,
  className,
  onDark = false,
}: {
  agent: string;
  className?: string;
  onDark?: boolean;
}) {
  const mark = MARKS[agent];
  if (mark === undefined) return null;
  return (
    <span
      aria-hidden="true"
      data-agent={agent}
      className={cn("inline-flex", mark.chip === true && "rounded-sm bg-white p-px")}
    >
      <img src={(onDark ? mark.dark : undefined) ?? mark.light} alt="" className={cn("size-4 shrink-0", className)} />
    </span>
  );
}
