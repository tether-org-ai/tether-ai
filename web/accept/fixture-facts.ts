/**
 * Facts about the fixture home (`claude/2.1.339`, `codex/0.177.4`, `opencode/2.5.1`, `cursor/3.35.11`,
 * `cursor-cli/2.0.21`, `antigravity/2.39.0` and `antigravity-cli/1.5.30` of `tests/fixtures/home` in one folder) and the overlay `scripts/accept.sh` adds to its
 * copy (`fixture-overlay.json`), as the acceptance specs need them. How each was found:
 *
 * - UNIQUE_PHRASE: every word of 11 letters or more across the six transcripts was counted; "ommaldoariu" is the only
 *   one that occurs once, in a single record, a user message on the active path
 *   (`grep -c ommaldoariu .claude/projects/*\/*.jsonl` gives 1 for one file, 0 for the others).
 * - EXPORT_SESSIONS: the three transcripts with the most user and assistant text, two of them with branches.
 * - SKILL_NAME: the `name:` of the one skill, `.claude/skills/dir27/SKILL.md`.
 * - The MCP servers and SECRET_VALUE: the fixture has none (every `mcpServers` in `.claude.json` is empty), so the
 *   harness adds them from `fixture-overlay.json`, the same way the API tests do.
 */
import { env } from "./helpers";

export const UNIQUE_PHRASE = "ommaldoariu";
export const UNIQUE_SESSION = "c8d3ee27-6b93-4b4e-a7ee-8c0fe7afbfb9";
export const UNIQUE_MESSAGE = "86de2a89-2a33-4971-acba-672c4c8c4be8";

export const EXPORT_SESSIONS = [
  "dd7f4159-a88b-4efd-aa97-b13ae13160f9",
  "d7afa19a-b296-4261-aa15-53e5ff43b65e",
  "2cd4a07e-aabd-4749-a76c-ff895fd69b29",
] as const;

export const SKILL_NAME = "ltordtqto-drueispn-tioriepteoaas";

/** In both `.claude.json` and Claude Desktop's config, with a secret in its environment. */
export const MCP_SERVER = "acceptance-search";
/** In Claude Desktop's config only. */
export const MCP_DESKTOP_ONLY = "acceptance-docs";
export const SECRET_NAME = "SEARCH_API_KEY";
/** Made up for each run by the harness, which writes it into the overlay's copy. */
export const SECRET_VALUE = env("TETHER_E2E_SECRET");

/** The Codex session with a reply (the other ends at its prompt), by the id in its rollout's name. */
export const CODEX_SESSION = "df788154-dfb4-4390-ada7-a1908d86f60e";
/** In `.codex/config.toml`, and the one skill under `.codex/skills`. */
export const CODEX_MCP_SERVER = "docs";
export const CODEX_SKILL_NAME = "release-notes";

/** An OpenCode session with tool calls between its replies. One other session in that database is archived. */
export const OPENCODE_SESSION = "ses_16ae46d3bsgm1jp0p2hjwikuwa";
/** In `.config/opencode/opencode.jsonc`, and the one skill under `.config/opencode/skills` (named as Codex's is). */
export const OPENCODE_MCP_SERVER = "tickets";
export const OPENCODE_SKILL_NAME = "release-notes";

/** A Cursor chat with a text mirror, which the export is checked against. */
export const CURSOR_CHAT = "c0000001-0000-4000-8000-000000000001";
export const CURSOR_CHAT_TITLE = "What a greeting is";
/** A Cursor CLI session, and what was said in it. */
export const CURSOR_CLI_SESSION = "00000001-0000-4000-8000-000000000001";
export const CURSOR_CLI_TEXTS = [
  "Explain in one plain sentence what a greeting is",
  "A greeting is a short message.",
  "thanks again",
  "You are welcome.",
] as const;
/** In `.cursor/mcp.json`, and the one skill under `.cursor/skills` (named as Codex's is). */
export const CURSOR_MCP_SERVER = "tracker";
export const CURSOR_SKILL_NAME = "release-notes";

/** An Antigravity conversation with tool calls and an error, and one it wrote no transcript of. */
export const ANTIGRAVITY_SESSION = "a1000000-0000-4000-8000-000000000001";
export const ANTIGRAVITY_NO_TRANSCRIPT = "Explain the build";
/** The one conversation of the Antigravity CLI. */
export const ANTIGRAVITY_CLI_SESSION = "c1000000-0000-4000-8000-000000000001";
/** In `.gemini/config/mcp_config.json`, and the one skill under `.gemini/config/skills` (named as Codex's is). */
export const ANTIGRAVITY_MCP_SERVER = "remote";
export const ANTIGRAVITY_SKILL_NAME = "release-notes";
