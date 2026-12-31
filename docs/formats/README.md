# Agent formats: overview and source of truth

This folder is the **source of truth for how each agent stores sessions and accounts**. The adapters are built from it. It comes from a read-only inspection of one Linux machine on 13 December 2026. Each agent has its own report with the evidence; this page compares them.

| Report | Agents covered | Versions inspected |
|---|---|---|
| [claude.md](claude.md) | Claude Code CLI, Claude Desktop | CLI 2.1.339, Desktop 19.9903.1 (bundled Claude Code 2.1.345) |
| [codex.md](codex.md) | Codex CLI, ChatGPT desktop app | Codex 0.177.4 (CLI and bundled copy), ChatGPT 26.1209 |
| [cursor.md](cursor.md) | Cursor desktop, the `cursor-agent` / `agent` CLI | Cursor 3.34.14, CLI "grok 2.0.21" |
| [opencode.md](opencode.md) | OpenCode CLI, OpenCode desktop | 2.5.1 (both) |
| [antigravity.md](antigravity.md) | Antigravity desktop, `agy` CLI | Desktop 2.39.0, CLI 1.5.30 |
| [copilot.md](copilot.md) | Copilot CLI and VS Code agent host, Copilot Chat in VS Code | Copilot agent 1.0.103 |

> [!IMPORTANT]
> **How much to trust each report.** Claude Code has 23 real transcripts and is well covered. The others were inspected on very small data (Codex: 1 session, OpenCode: 4, Antigravity: 2, Cursor: 3 desktop chats and 1 CLI session). Anything the data did not show is marked **TBV** (to be verified). The "Data still needed" list at the end says which sessions to create so the gaps can be closed before each adapter is finished.

> [!NOTE]
> **Privacy of this inspection.** Credential files were listed (name, size, date) and never opened. Databases were copied to a scratch folder and read there. Message text appears nowhere in these reports; only field names, types and shapes do. Reports must stay that way: when adding evidence, use placeholders.

## Agents as Tether.ai shows them

**Rule:** a CLI and a desktop app that share their sessions are **one agent**, and each session gets a surface label. Apps that keep sessions in separate places are **separate agents**, even when they share a login or config files.

| Agent in Tether.ai | Id | Surfaces (session label) | Why |
|---|---|---|---|
| Claude | `claude` | Desktop, CLI, VS Code | One transcript store; Desktop adds pointers |
| Codex | `codex` | CLI, desktop (ChatGPT app) | One `~/.codex`, same Codex binary |
| OpenCode | `opencode` | CLI, desktop | One database through one service |
| Antigravity | `antigravity` | Desktop | Own session folder `~/.gemini/antigravity/` |
| Antigravity CLI | `antigravity-cli` | CLI | Own session folder `~/.gemini/antigravity-cli/`; shares the Google login and `~/.gemini/config` (projects, MCP, skills, workflows) with Antigravity (decided 14 December) |
| Copilot CLI | `copilot-cli` | CLI, VS Code | One store `~/.copilot/session-state/`, shared by the `copilot` command and the VS Code agent host (`client_name` tells them apart) |
| Copilot | `copilot` | VS Code | Own store in VS Code's `chatSessions/` folders |
| Cursor | `cursor` | Desktop | Own store and login |
| Cursor CLI | `cursor-cli` | CLI | Own store and login in `~/.grok`; shares only `~/.cursor` rules, skills and `mcp.json` |

MCP servers and skills are shown **per config file**, not per agent: Claude has two MCP configs (Claude Code's and Claude Desktop's chats), while Cursor and Cursor CLI read the same `~/.cursor/mcp.json`, and Antigravity and Antigravity CLI read the same `~/.gemini/config/` (MCP and skills). A change to a shared file shows under both agents.

## 1. How each agent stores sessions

| Agent | Engine | Where | Unit of storage | Reading the messages |
|---|---|---|---|---|
| Claude Code | Append-only JSONL | `~/.claude/projects/<encoded-cwd>/<id>.jsonl` | One file per session, a tree of records linked by `parentUuid` | Parse JSON lines; follow `parentUuid` from the leaf |
| Claude Desktop | Same transcripts, plus pointer files | `~/.config/Claude/claude-code-sessions/<acct>/<org>/local_<id>.json` | One small JSON pointer per session (title, archive flag, `cliSessionId`) | Read the pointer, then the transcript it names |
| Codex (CLI and ChatGPT desktop) | JSONL rollouts, with SQLite indexes | `~/.codex/sessions/YYYY/MM/DD/rollout-<ts>-<id>.jsonl`, indexes in `~/.codex/state_5.sqlite` | One file per session; line 1 is `session_meta` | Parse JSON lines (`{ordinal, timestamp, type, payload}`) |
| Cursor desktop | SQLite (WAL) | `~/.config/Cursor/User/globalStorage/state.vscdb` | `composerData:<id>` row plus content-addressed message blobs (`agentKv:blob:<sha256>`) | Decode a protobuf list of hashes, then load each JSON blob (partly decoded) |
| Cursor desktop, since 3.35.11 | SQLite per chat | `~/.grok/agent-host-daemon/sessions/<id>/session.sqlite` and `meta.json` | As the CLI, but messages and turns are numbered rows that the root names by range | Put the root together from its rows, then as desktop |
| Cursor CLI (`agent`, really "Grok Build") | SQLite per session | `~/.grok/agent-host/sessions/<id>/session.sqlite` and `meta.json` | One folder per session; same two-table key-value schema and blob design as the desktop | Same as desktop |
| OpenCode (CLI and desktop) | One SQLite database (WAL) | `~/.local/share/opencode/opencode.db` | Rows: `session_v2`, `session_message` (ordered by `seq`) | JSON in `session_message.data`; tool calls and reasoning inside `content[]` |
| Antigravity desktop | One SQLite file per conversation, plus a JSONL transcript | `~/.gemini/antigravity/conversations/<id>.db`, `~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript.jsonl` | One `.db` per conversation (protobuf blobs, not encrypted) | Read `transcript.jsonl` (plain JSON lines); the protobuf steps are optional |
| Antigravity CLI (`agy`) | Same layout, separate folder | `~/.gemini/antigravity-cli/...` | Same | Same |
| Copilot CLI (and VS Code agent host) | JSONL event log plus a YAML metadata file | `~/.copilot/session-state/<id>/events.jsonl` and `workspace.yaml` | One folder per session; a tree of events linked by `parentId` | Stream the lines; map `user.message`, `assistant.message` and `tool.execution_*`; skip `model.*` and `hook.*` ([report](copilot.md)) |
| Copilot Chat (VS Code) | JSONL patch log | `<VS Code user dir>/workspaceStorage/<hash>/chatSessions/<id>.jsonl` | One file per chat; line 1 is a snapshot, later lines patch it | Apply the patches in order. Message shapes not yet seen ([report](copilot.md)) |

Session lists come from: the folder walk (Claude, Codex), the `threads` table (Codex, faster), `composerHeaders` (Cursor), `session_v2` (OpenCode), `conversation_summaries.db` (Antigravity: title, preview, step count, timestamps, workspace).

**What the agents have in common:** every session has an id, a working directory or project, timestamps, a title (often generated), model and token information, and messages with tool calls paired to tool results. This is what the UIR keeps. **What differs most:** how messages are linked (a tree in Claude, a flat ordered list in Codex and OpenCode, hashes in Cursor), and where the project is recorded (in each record, in a header row, or in a separate projects file).

## 2. How each agent manages accounts

| Agent | Accounts at once | Where the login lives (never read) | Non-secret account hint | How to have several |
|---|---|---|---|---|
| Claude Code | One per config folder | `~/.claude/.credentials.json` | `oauthAccount` in `~/.claude.json` (id, email, organization); `session-owner` records in newer transcripts | One folder per account, chosen with `CLAUDE_CONFIG_DIR` |
| Claude Desktop | Several | Token cache in `~/.config/Claude/config.json`, Electron cookies | The account and organization ids in the pointer path; `lastKnownAccountUuid` | Built in: sign in to more accounts; each gets a folder |
| Codex | One per `CODEX_HOME` | `~/.codex/auth.json` | `creator_account_id` / `creator_user_id` in `session_meta` and the `threads` table (ids, not names) | One `CODEX_HOME` folder per account (for example `~/.codex-work`); no in-app list |
| Cursor desktop | One | `cursorAuth/*` keys in `state.vscdb` | `cachedEmail` and `stripeMembershipType` in the same keys (plan and email only) | VS Code profiles or `--user-data-dir` (none exist here) |
| Cursor CLI (Grok Build) | One | `~/.grok/auth.json` | Not read (TBV) | Unknown |
| OpenCode | Several per provider | `credential` table (secret column never read) | `credential.label` and `active` (TBV) | Built in: `opencode auth login/switch/list`; or separate XDG folders |
| Antigravity | One Google account | OS keyring (shared by desktop and CLI) | `lastLoginUsername` in `app_storage.json`, which Tether.ai reads | `AGY_ACCOUNT` in the CLI suggests several (TBV) |

**Consequence for Tether.ai.** Only Claude Desktop and OpenCode have accounts *inside* the app. For Claude Code and Codex an "account" is a data folder, so the profile is the folder. For Cursor, Antigravity and the Cursor CLI there is one account per machine, so the profile is just the agent. Sessions carry an account hint only in newer Claude transcripts (`session-owner`) and in Codex (`creator_*` ids); everywhere else the account is implied by which folder or file the session is in.

## 3. How the CLI and the desktop app are connected

| Agent | Same session store? | Same ids? | Same login? | How they are connected |
|---|---|---|---|---|
| Claude | **Yes.** Desktop's Code tab writes to `~/.claude/projects/` | Desktop pointer has its own id plus `cliSessionId` = the transcript id | No (separate sign-in; can be the same account) | Desktop bundles its own Claude Code (2.1.345) and starts it; the pointer file only decides what appears in Desktop's sidebar |
| Codex | **Yes.** One `~/.codex` | Same rollout ids | Same `auth.json` (probably, TBV) | ChatGPT desktop bundles `/usr/lib/chatgpt/resources/codex` (same 0.177.4) and runs `codex app-server` on `~/.codex`. Its own `~/.codex/sqlite/codex.db` is a thread catalog that also lists ChatGPT cloud threads with no local file |
| Cursor | **No.** Desktop uses `~/.config/Cursor`; the CLI uses `~/.grok` | Different | Different | They share only `~/.cursor` rules, skills and `mcp.json`, and both write a text mirror `agent-transcripts/<id>/<id>.jsonl`. The "Cursor CLI" here is the Grok Build agent with Cursor compatibility, not a Cursor-made session client |
| OpenCode | **Yes.** One database | Same | Same | One background HTTP service (`opencode serve --service`, loopback, `~/.local/state/opencode/service.json`) owns the database; both the CLI and the desktop app (which bundles an identical binary) talk to it |
| Antigravity | **No, but same schema.** Desktop `~/.gemini/antigravity`, CLI `~/.gemini/antigravity-cli` | Different (the CLI index also lists the desktop conversation) | Same Google login (keyring) | Both run the same Go "language server" engine with different data folders; they share `~/.gemini/config` (projects, MCP, skills, workflows) |

## 4. What this means for the design

1. **Four of the five families share storage between CLI and desktop** (Claude, Codex, OpenCode, and Antigravity's schema), so one adapter per family is right, and each adapter reads one or two roots. Cursor needs **two readers** (desktop and the Grok Build CLI) in one adapter, with separate profiles.
2. **Antigravity is a much better case than feared.** The conversations are SQLite with plain protobuf, and a plain JSONL transcript exists. v0.1 can read messages from `transcript.jsonl`, not only list metadata. The "content not supported yet" fallback stays for conversations without a transcript.
3. **Cursor desktop is the hardest.** Messages are hashed blobs referenced from a protobuf list, and tool-call shapes are not yet seen. Plan: list sessions from `composerHeaders` in v0.1, read messages from the `agent-transcripts` text mirror when the blobs can't be decoded.
4. **OpenCode is the easiest.** One database with a clear schema. Its credentials live in the same database, so the adapter must open it with an explicit table allow-list.
5. **Account attribution** is by folder for Claude and Codex, by pointer path for Claude Desktop, and by `credential` for OpenCode (not per session). Do not promise per-session accounts for Cursor and Antigravity.
6. **Codex has a file named `~/.codex/external_agent_session_imports.json`**, which by its name records sessions imported from other agents. It fits ADR-11 (prefer the agent's own importer); its content was not read, so how a Claude to Codex transfer must interact with it is TBV.
7. **Every agent changes fast** (Codex `state_5` with 64 migrations, OpenCode 75 migrations, per-record `ordinal` in Codex). Adapters gate on the version fields listed in each report and fall back to read-only.
8. **Live guards differ.** Claude has `~/.claude/sessions/<pid>.json`; OpenCode has `service.json` and `locks/`; Codex has an `app-server` process; Cursor and Antigravity need process checks only.

## 5. Common safety rules for every adapter

- Never open: `.credentials.json`, `auth.json` (Claude, Codex, Grok), `cursorAuth/*`, `secret://*`, `mcpOAuth.*`, OpenCode's `credential.value`, Electron `Cookies` and `Local Storage`, OS keyring.
- Never export or log: Cursor's `composerData.blobEncryptionKey` and `speculativeSummarizationEncryptionKey` (the inspection saw them; they must never leave the process).
- Open SQLite read-only (`mode=ro`) and tolerate WAL; if the file is busy, retry or read a copy. Select explicit columns and tables, never `SELECT *` on tables that may hold secrets.
- Treat unknown record and field types as passthrough, and keep them for same-agent rebuilds.

## Data still needed (please create)

The step-by-step checklist, with the sandbox folder and the exact prompts, is in [test-sessions.md](test-sessions.md).

| Agent | Create this | Why |
|---|---|---|
| Codex | 2 more sessions in the **ChatGPT desktop app** and 1 CLI session with a file edit and a shell command; archive one | Desktop `originator` and `source` values, tool-call records, archive and delete behaviour |
| Cursor | A desktop chat that edits a file and runs a command; a Cursor CLI session that completes; one chat in a project folder | Tool-call and attachment blobs; CLI account hint; the legacy `bubbleId` format may be absent |
| OpenCode | A session with a tool call, a fork, and a sub-agent task; add a project `opencode.json` with an MCP server; run `opencode auth list` | `parent_id`, `session_part`, config and MCP shapes, credential labels |
| Antigravity | Two more conversations in a project folder with a file edit and a plan artifact; try the CLI with `AGY_ACCOUNT` set | Artifacts, step types, multi-account behaviour |
| Claude | A second `CLAUDE_CONFIG_DIR` profile with one session; one Desktop session that you rewind | Multi-profile layout; sessions that span several transcript ids |

<sub>Every adapter's work starts from the matching report. If a report and the code disagree, fix the report first, then the code.</sub>
