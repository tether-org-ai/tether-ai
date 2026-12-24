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
 * An agent's mark from `docs/design/brand/`, in the version that suits what it is on: the page, which is light or dark
 * with the theme, or something that is `dark` (the side rail) or `white` in both themes. On dark, Codex, Cursor and
 * Copilot use their white marks. It is decoration: the name next to it says which agent it is, so it has no text of its
 * own. An agent without a mark shows nothing.
 */
export function AgentMark({
  agent,
  className,
  on = "page",
}: {
  agent: string;
  className?: string;
  on?: "page" | "dark" | "white";
}) {
  const mark = MARKS[agent];
  if (mark === undefined) return null;
  const image = cn("size-4 shrink-0", className);
  return (
    <span
      aria-hidden="true"
      data-agent={agent}
      className={cn("inline-flex", mark.chip === true && "rounded-[3px] bg-white")}
    >
      {on === "page" && mark.dark !== undefined ? (
        <>
          <img src={mark.light} alt="" className={cn(image, "dark:hidden")} />
          <img src={mark.dark} alt="" className={cn(image, "hidden dark:block")} />
        </>
      ) : (
        <img src={(on === "dark" ? mark.dark : undefined) ?? mark.light} alt="" className={image} />
      )}
    </span>
  );
}
