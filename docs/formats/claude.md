# Claude (Claude Code CLI and Claude Desktop): sessions, accounts and CLI/desktop relation

## Summary

- **One transcript store for both.** Claude Code CLI and Claude Desktop's Code tab both write session transcripts to `~/.claude/projects/<encoded-cwd>/<session-id>.jsonl`. Desktop runs its own bundled copy of Claude Code underneath.
- **Desktop adds a pointer file per session**, `~/.config/Claude/claude-code-sessions/<account-uuid>/<org-uuid>/local_<id>.json`. It holds the title, archive flag, model and the id of the CLI transcript (`cliSessionId`). All 11 pointers on this machine resolve to a transcript.
- **Accounts are separate on each surface.** The CLI has one signed-in account in `~/.claude.json` (`oauthAccount`). Desktop keeps one folder per account and organization. The transcript store does not split by account, but newer transcripts carry a `session-owner` record with the account and organization ids.
- **Multiple CLI accounts** mean several config folders chosen with `CLAUDE_CONFIG_DIR` (none exist on this machine).
- **Live state** is in `~/.claude/sessions/<pid>.json`, one file per running process.

## Environment inspected

| Item | Value |
|---|---|
| Date | 13 December 2026 |
| OS | Linux (Ubuntu), home `/home/<user>` |
| Claude Code CLI | 2.1.339 (`~/.local/bin/claude`) |
| Claude Desktop | deb `claude-desktop` 19.9903.1, bundled Claude Code 2.1.345 in `~/.config/Claude/claude-code/2.1.345` |
| Data inspected | 6 project folders, 23 transcripts, 81,654 records, 11 Desktop pointers in 2 accounts |
| Method | `ls`, `stat`, `jq`-style key listing in Python. Credential files were listed, never read. Message text was not read |

## Data map

| Path | What | Durable or cache | Read while running? |
|---|---|---|---|
| `~/.claude/projects/<encoded-cwd>/<id>.jsonl` | Session transcript (append-only JSONL) | Durable | Yes, but the last line may be half written |
| `~/.claude/projects/<encoded-cwd>/<id>/subagents/*.jsonl` | Sub-agent transcripts of that session | Durable | Yes |
| `~/.claude/projects/<encoded-cwd>/<id>/tool-results/` | Large tool outputs stored outside the transcript | Durable | Yes |
| `~/.claude/projects/<encoded-cwd>/memory/` | Per-project auto-memory files | Durable | Yes |
| `~/.claude/history.jsonl` | Prompt history for the input box: `display`, `pastedContents`, `timestamp`, `project`, `sessionId` | Durable | Yes |
| `~/.claude/sessions/<pid>.json` and `<pid>.<hash>.key` | Running-process registry: `pid`, `sessionId`, `cwd`, `startedAt`, `version`, `kind`, `entrypoint`, `status`, `name`. The `.key` files hold a peer token (secret, never read) | Cache | Yes. Use it for the live guard |
| `~/.claude/session-env/<id>/` | Per-session environment folders | Cache | Yes |
| `~/.claude/file-history/<id>/<hash>@vN` | File checkpoints for rewind | Durable (long) | Yes |
| `~/.claude/shell-snapshots/` | Shell environment snapshots | Cache | n/a |
| `~/.claude/plans/*.md` | Plan-mode documents | Durable | Yes |
| `~/.claude/ide/<port>.lock` | IDE integration lock files | Cache | n/a |
| `~/.claude/skills/<name>/SKILL.md` | User skills (also `~/.claude/skills/synced/`) | Durable | Yes |
| `~/.claude/plugins/` | Plugin marketplaces, installed plugins, cache | Mixed | Yes |
| `~/.claude/settings.json` | User settings (`enabledPlugins`, `modelSettings`, `theme`, ...) | Durable | Yes |
| `~/.claude/.credentials.json` | **Credentials (secret).** `claudeAiOauth` holds the tokens plus `accountUuid`, `organizationUuid` and `subscriptionType`; `mcpOAuth` holds connector tokens. Not needed for the account, and tokens are never kept | Durable | Not read |
| `~/.claude.json` | Global state: `oauthAccount`, per-project settings (`projects.<path>`: trust, `mcpServers`, last-session cost), feature-flag caches | Durable, rewritten often | Yes, but is rewritten while the CLI runs |
| `~/.claude/policy-limits.json`, `remote-settings.json` (+ `.signature.json`) | Organization policy, signed | Cache | Yes |
| `~/.config/Claude/claude-code-sessions/<acct>/<org>/local_<id>.json` | Desktop session pointer | Durable | Yes |
| `.../<acct>/<org>/archived-sessions.idx` | Archive index (`{"v":1,...}`) | Durable | Yes |
| `.../<acct>/<org>/deleted_<id>` | 13-byte tombstone of a deleted session | Durable | Yes |
| `.../<acct>/<org>/scheduled-tasks.json`, `account-plugins-sent.json`, `waiting-input/` | Desktop scheduled tasks and bookkeeping | Durable | Yes |
| `~/.config/Claude/claude-code/<version>/` | Claude Code binary bundled with Desktop | Cache | n/a |
| `~/.config/Claude/scratch-workspaces/<acct>/<org>/scratch-<date>-<hash>/` | Working folders for Desktop sessions with no project (appear as `cwd`) | Durable | Yes |
| `~/.config/Claude/local-agent-mode-sessions/<acct>/<org>/` | Desktop "agent mode" (Cowork) data | Durable | Yes |
| `~/.config/Claude/config.json` | Desktop app config. Contains `oauth:tokenCache*` (**secret**, never read), `lastKnownAccountUuid`, `lastActiveOrgUuid` | Durable | Never read in full |
| `~/.config/Claude/claude_desktop_config.json` | Desktop settings (`preferences`); MCP servers live here under `mcpServers` when present (none on this machine) | Durable | Yes |
| `~/.config/Claude/mcp-user-tool-toggles.json` | Per-tool MCP on/off toggles | Durable | Yes |
| `~/.config/Claude/Cookies`, `Local Storage`, `IndexedDB`, `Partitions` | Electron web data (browser login) | Cache and secret | Never |

## Sessions

### Identity and location

- A session is one file `<session-id>.jsonl`, where `<session-id>` is a UUID. The folder is the working directory with every `/` and `.` replaced by `-` (for example `/home/u/code/app` becomes `-home-u-code-app`). The mapping loses information (a real `-` and a `/` look the same), so read the true `cwd` from inside the transcript, never decode the folder name.
- Every record carries `sessionId`. Records of the conversation (`user`, `assistant`, `attachment`, `system`) also carry `uuid`, `parentUuid`, `timestamp`, `cwd`, `gitBranch`, `version`, `entrypoint`, `isSidechain` and `userType`.
- `parentUuid` makes the conversation a tree. Rewinds and edits create branches. The active path is found by following `parentUuid` back from the leaf. `last-prompt` records give `leafUuid`.
- **Compaction cuts that chain on purpose.** It writes a `system` record with `subtype: compact_boundary`, `parentUuid: null` and `logicalParentUuid`, the record the history continues from, then a `user` record with `isCompactSummary` that summarises the history for the model. To read the whole session, follow `logicalParentUuid` across the boundary. Two cases need care (seen in 2.1.351 and earlier): the named record can be missing from the file (continue from the last message before the boundary), and a continued session can open with a boundary that names a message written after it (following it would loop).
- `entrypoint` tells the surface: `cli`, `claude-desktop` or `claude-vscode` were seen.
- A session folder `<session-id>/` may sit beside the file, with `subagents/` (sub-agent transcripts, `isSidechain: true`) and `tool-results/`.

### Record types seen (30, across Claude Code 2.1.317 to 2.1.339)

| `type` | Count | Meaning | Key fields |
|---|---|---|---|
| `user` | 9,691 | User prompt or a tool result sent back | `message{role,content}`, `toolUseResult`, `promptId`, `permissionMode`, `origin`, `turnOrigin` |
| `assistant` | 16,791 | Model reply, one record per content block | `message{id,model,content[],usage,stop_reason}`, `requestId`, `effort`, `thinkingDurationMs` |
| `attachment` | 7,957 | Injected context (files, reminders, hooks, skills listing) | `attachment{...}`, `renderedRole` |
| `system` | 369 | Events. Subtypes: `turn_duration`, `stop_hook_summary`, `api_error`, `local_command`, `informational`, `compact_boundary` | `subtype`, `durationMs`, `messageCount` |
| `last-prompt` | 3,741 | Pointer to the last prompt and the leaf | `lastPrompt`, `leafUuid` |
| `mode`, `permission-mode` | 3,162 | Current mode | `mode`, `permissionMode` |
| `ai-title`, `custom-title`, `agent-name` | 7,455 | Session title (automatic, user-set) and agent name | `aiTitle`, `customTitle`, `agentName` |
| `session-owner` | 2,742 | **Which account owns the session** | `accountUuid`, `organizationUuid` |
| `file-history-snapshot`, `file-history-delta` | 732 | Checkpoints for rewind | `messageId`, `snapshot` |
| `api-request`, `api-request-blob`, `api-request-shape`, `api-request-route` | 15,718 | De-duplicated copies of what was sent to the API | `hash`, `shapeHash`, `params` |
| `queue-operation` | 1,016 | Queued prompts | `operation`, `content` |
| `bridge-session`, `data-flow-records`, `data-flow-incomplete` | 5,237 | Remote-control and data-flow bookkeeping | varies |
| `pr-link` | 2,465 | Pull request linked to the session | `prNumber`, `prUrl`, `prRepository` |
| `cost-state` | 70 | Running cost and usage per model | `totalCostUSD`, `modelUsage` |
| `tools-used` | 226 | Tool names used | `tools[]` |
| `relocated`, `derived-from` | 234 | Session moved or derived from another | varies |
| `atis-latch`, `isolation-latch`, `artifact-autoreact-ledger`, `denial-counts` | 340 | Internal state | varies |

An adapter must treat the type list as open: unknown types are skipped and preserved (UIR `native`).

### Thinking and the organization (seen on 21 December 2026, Claude Code 2.1.353)

A `thinking` block has only `type`, `thinking` and `signature`; the signature belongs to the organization that produced it. Claude Code records the organization it is signed in to as `attachment` records with `attachment.type: credential_org` (`accountUuid`, `organizationUuid`), several times per session, and `compact_boundary` records list `compactMetadata.preCompactOrganizations`. When a session is resumed in another organization, Claude Code appends a new `credential_org` and a `system` record (`subtype: informational`, `level: warning`) saying it cannot use thinking from another organization, then generates new thinking. Nothing is lost and the original keeps its thinking. Copying or moving a Desktop session to an account of another organization therefore shows this notice; Tether.ai warns about it in the preview and does not edit the thinking. `session-owner` is not what triggers it. Removing the thinking blocks keeps the `parentUuid` chain intact (tested on fixtures) but was not tried in Claude Code.

### Message content blocks

`message.content` is a string (older records) or a list of blocks: `text`, `thinking` (with a `signature` that is valid only for the original provider), `tool_use` (`id`, `name`, `input`), `tool_result` (`tool_use_id`, `content`, `is_error`), `image`. Tool results are paired by `tool_use_id`. `toolUseResult` on the user record holds a structured copy of the result (dict, list or string). Large outputs are written to `tool-results/` and referenced.

### How to list sessions

1. Walk `~/.claude/projects/*/*.jsonl` (and every other `CLAUDE_CONFIG_DIR`).
2. For each file read the first records until a conversation record gives `cwd` and `entrypoint`, and scan for the latest of `ai-title` / `custom-title` for the title; fall back to the first user prompt.
3. Message count and last-activity time come from one pass or from the file's mtime. Token and cost totals come from the last `cost-state` or the sum of `assistant.message.usage`.
4. Skip files with zero conversation records.

### How to read one session in order

Parse all lines, keep `user`, `assistant`, `attachment` and `system` records, build the tree by `parentUuid` (`logicalParentUuid` on a compaction boundary), and follow from the leaf (`last-prompt.leafUuid`, else the last conversation record) to the root. Merge consecutive `assistant` records that share `message.id` (one API response split across blocks). Pair `tool_use` with `tool_result`. Ignore `api-request*` for display.

### Deletion and archive

- **CLI:** there is no delete command. Deleting means removing `<id>.jsonl`, its `<id>/` folder, its `file-history/<id>/` and `session-env/<id>/`.
- **Desktop:** deleting leaves a 13-byte `deleted_<local-id>` tombstone next to the pointers; archiving sets `isArchived: true` in the pointer and adds the id to `archived-sessions.idx`. Neither removes the transcript (to be verified for deletes).

## Accounts

### CLI

- The signed-in account is `oauthAccount` in `~/.claude.json`. Non-secret fields: `accountUuid`, `emailAddress`, `displayName`, `organizationUuid`, `organizationName`, `organizationType`, `organizationRole`, `billingType`, `seatTier`, rate-limit tiers. The token is in `~/.claude/.credentials.json` (not read). The same state file also has `knownAccounts`: one entry per account the CLI has met, keyed by account uuid, with `emailAddress` and `organizations` (organization uuid to name). That is where a Claude Desktop account the CLI is not signed in to gets its e-mail. Desktop's own pointer files and `config.json` name no account, and its `oauth:tokenCache` is encrypted.
- **Several accounts** are made with separate config folders: set `CLAUDE_CONFIG_DIR=~/.claude-work`, and Claude Code then uses `~/.claude-work/.claude.json`, `.credentials.json`, `projects/`, `skills/` and so on. Each folder is a complete, independent profile. Only `~/.claude` exists here, so this is from documentation and earlier research, marked TBV.
- `claude auth status` shows the current account (not run; it reads credentials).

### Desktop

- One folder per account and organization: `~/.config/Claude/claude-code-sessions/<account-uuid>/<org-uuid>/`. Here: 2 accounts, one organization each. The CLI's `accountUuid` and `organizationUuid` match one of these folders, so the CLI is signed in to the same account as one Desktop account.
- **Third-party inference** (Claude Desktop run with another model provider) has a data folder of its own, `~/.config/Claude-3p/`, with the same layout: `claude-code-sessions/<uuid>/00000000-0000-4000-8000-000000000001/local_<id>.json`, and a `<org>.profile-origin.json` beside the folder (`mode: "local"`). It names no account. Its transcripts are in `~/.claude/projects/` like all others, and their `session-owner`, where there is one, is the CLI's account, so only the pointer tells that a session belongs to this mode. Seen on 23 December 2026 on Linux; the macOS folder is assumed to be `~/Library/Application Support/Claude-3p` (TBV).
- `config.json` holds `lastKnownAccountUuid`, `lastActiveOrgUuid` and the secret token cache.
- A session is visible only in the sidebar of the account whose folder holds its pointer. To show a session in another account, its pointer file is copied into that account's folder.

### Where an account shows up on a session

- Pointer path (Desktop sessions only).
- `session-owner.accountUuid` / `organizationUuid` records inside transcripts (2,742 records; present in 5 of 23 transcripts here, the newer ones). Older transcripts have no account information, so they cannot be assigned to an account by content.
- One transcript store holds sessions of every account (a session of the second Desktop account sits in the same `~/.claude/projects/` as the CLI's).

## CLI and desktop

| Question | Answer (evidence) |
|---|---|
| Same transcript store? | Yes. Every Desktop pointer's `cliSessionId` is a transcript in `~/.claude/projects/`. Re-checked on 14 December: of 27 transcripts, 24 were started in Desktop and every one of them is named by a pointer (as `cliSessionId` or in `priorCliSessionIds`); 1 was started in the CLI and 2 in VS Code, and none of those 3 has a pointer |
| Same ids? | The Desktop pointer has its own id (`local_<uuid>`, `sessionId`) and `cliSessionId` (the transcript id). `priorCliSessionIds` and `rewindEdges` list earlier transcripts of the same Desktop session (a Desktop session can span several transcripts after a rewind or restart). `priorCliSessionIds` is in order, the last one left at the end; Desktop shows one session and opens only `cliSessionId` |
| Does the CLI see Desktop sessions? | Yes, as ordinary sessions of their working directory: `claude --resume <cliSessionId>` works (by design; not run here) |
| Does Desktop see CLI sessions? | No. A session started in the CLI (or VS Code) has no pointer, so it does not appear in the Desktop sidebar. Visibility is one-way: the CLI can open every transcript, Desktop shows only those with a pointer in the signed-in account's folder |
| Can a session move between surfaces? | Yes, and it is recorded. `entrypoint` is written on every record, so it changes mid-file when a session is continued elsewhere. 4 transcripts here were started in Desktop and continued in the CLI (one then went back to Desktop) |
| Is it synced? | Not in the sense of a live sync. They share files, but Desktop is not told about new CLI sessions, each surface runs its own Claude Code version, and the logins are separate |
| Same login? | No. Desktop and CLI sign in separately (token cache in `config.json` and credentials in `.credentials.json`), though both can be the same account |
| Same settings, skills, MCP? | Skills and plugins in `~/.claude/` are shared with the bundled Claude Code. MCP servers for Desktop chats live in `claude_desktop_config.json`; Claude Code MCP in `~/.claude.json` (`projects.<path>.mcpServers` and a top-level `mcpServers`) and project `.mcp.json` |
| Which binary runs a Desktop session? | The one bundled in `~/.config/Claude/claude-code/<version>/` (2.1.345 here, newer than the CLI 2.1.339). Transcript `version` values differ by surface |
| Scratch folders | A Desktop session with no project uses `~/.config/Claude/scratch-workspaces/<acct>/<org>/scratch-<date>-<hash>`, so its transcript folder is `-home-<u>--config-Claude-scratch-workspaces-...` |

## MCP and skills

- **Claude Code MCP:** `~/.claude.json` top-level `mcpServers` (user scope) and `projects.<abs-path>.mcpServers` (local scope), project `.mcp.json` (shared). Shape: `{ "<name>": { "type": "stdio"|"http"|"sse", "command", "args", "env", "url", "headers" } }`. `enabledMcpjsonServers` / `disabledMcpjsonServers` per project record approvals. Secrets sit in `env` and `headers`: mask every value.
- **Plugin MCP:** a plugin's `.mcp.json` (servers at the top or under `mcpServers`), or what `mcpServers` in its `.claude-plugin/plugin.json` names. Installed plugins: `~/.claude/plugins/installed_plugins.json` (`plugins.<name>@<marketplace>[].installPath`), on when `enabledPlugins` of `settings.json` says so. Plugins of a claude.ai account: `~/.claude/plugins/synced/<org>_<account>/`, where `manifest.json` lists the folders and `~g2`, `~g3` at the end of a folder's name marks a newer copy. `claude mcp list` names them `plugin:<plugin>:<name>`. claude.ai connectors are not in any of these files.
- **Desktop MCP:** `claude_desktop_config.json` key `mcpServers` (same stdio shape), plus extensions (DXT) in `Claude Extensions`, and per-tool toggles in `mcp-user-tool-toggles.json`. No servers are configured on this machine, so the shape is TBV.
- **Skills:** `~/.claude/skills/<name>/SKILL.md`, project `.claude/skills/`, and those of plugins: `skills/<name>/` in the plugin, any folder the manifest's `skills` names, or a `SKILL.md` at the plugin's top. Claude calls them `<plugin>:<name>`. claude.ai also syncs skills of an account to `~/.claude/skills/synced/<org>_<account>/<name>/`, listed under `skills` in the `manifest.json` there; Claude calls them `anthropic-skills:<name>`.

## Concurrency and safety

- Transcripts are append-only and written while a session runs. A reader must tolerate a truncated last line and records that appear later with older timestamps.
- `~/.claude.json` is rewritten often (feature flags, usage); a reader must retry on a parse error and never write it while Claude Code runs.
- Live guard: a process is running for a session when `~/.claude/sessions/<pid>.json` exists with a live `pid` (check `procStart`) and the matching `sessionId`. `status` is `idle` or busy. For Desktop, also check for the Desktop process and the `waiting-input/` folder.
- Writes (R2 and later) must also handle `file-history/` and `session-env/` for deletes, and the pointer files and the archive index for Desktop.

## Version signals

- Each conversation record has `version` (Claude Code version that wrote it). The set seen: 2.1.317 to 2.1.339 for the CLI and up to 2.1.345 for Desktop.
- `~/.claude.json` has `migrationVersion` (15) and `lastOnboardingVersion`.
- The pointer has `recordKind` (`ccd` or absent) and no schema version. The archive index has `"v":1`.

## What an adapter should do (read-only v0.1)

1. List profiles: `~/.claude`, `~/.claude-*`, extra `CLAUDE_CONFIG_DIR` folders from `config.toml`, and every `~/.config/Claude/claude-code-sessions/<acct>/<org>/`.
2. List sessions from `projects/*/*.jsonl`; take `cwd` from the records.
3. For Desktop sessions, read the pointer for title, archived flag, model, `cwd` and `cliSessionId`; merge it into the transcript's session (ADR-10).
4. Assign accounts (decided 16 December 2026, in this order): the Desktop account whose folder lists the session (when several list it, the one `session-owner` names, then the first by id); else the account `session-owner` names; else the config folder's profile. The folder's profile alone is wrong for most sessions, because it only knows the CLI's *current* login while the transcripts of every account sit in it. A label given to one profile of an account names that account on its other profiles. Code: `src/tether/index/account.py`.
5. Read messages with the tree walk above; keep unknown records as native passthrough.
6. Read skills and MCP from the paths above, masking secret values.
7. Denylist: `.credentials.json`, `.claude.json` fields `oauthAccount` tokens, `config.json`, `Cookies`, `Local Storage`, `*.key` in `sessions/`.

## Unverified (TBV) and open questions

- Whether deleting a Desktop session removes the CLI transcript (tombstones exist; not tested).
- **What `session-owner` means.** In 5 transcripts the `session-owner` account differs from the account folder whose pointer lists the session, while the CLI and Desktop's active account are both the pointer's account. So `session-owner` is not "the Desktop account that shows this session"; the pointer folder is. Its real meaning is still unproven, so it ranks second: it places a session only when no Desktop folder lists it (on the maintainer's machine, 4 CLI sessions made while the CLI was signed in to the second account). Seen on 16 December: every transcript has at most one distinct owner.
- Whether Desktop accepts a pointer copied from another account as is, or checks account-specific fields (needed for FR-ACC-04 and FR-ACC-07).
- How a Desktop session that spans several `cliSessionId`s must be merged into one UIR session.
- `claude_desktop_config.json` `mcpServers` shape and extension (DXT) config, because none is configured here.
- `CLAUDE_CONFIG_DIR` layout on a machine with several profiles (documented, not seen here).
- Whether `session-owner` is written by all Claude Code versions from a given release (present in 5 of 23 transcripts).

## Records the interface does not show (read 20 December 2026, tried on 31 December 2026)

Tried with Claude Code 2.1.358 in an empty home, against a local stand-in for the API that kept each request: a transcript
written by hand was continued and also opened on the screen.

- `isMeta: true` appears only on `user` records (the `<local-command-caveat>` note, pasted image paths) and on `system`
  records. The model gets the text and the terminal does not show it. The code of the Desktop app reads the same flag and does
  not count such a record as something the person sent. `isVisibleInTranscriptOnly` is on the compaction summary
  (`isCompactSummary`), also a `user` record.
- No `assistant` record carries such a flag, so assistant text is always shown.
- A `tool_use` is sent to the model as it is also when Claude Code has no tool of that name (`GetDynamicTools`, `read_file`),
  with its `tool_result`. The terminal shows the known ones folded ("Read 1 file, listed 1 directory") and shows nothing for the
  unknown ones.
- Claude Code sends the ids of the calls as they are. Cursor's have a line break in them, which the API does not take
  (`^[a-zA-Z0-9_-]+$`).

So a session from another agent keeps every tool call as a call with its result right after it: under Claude Code's own name and
arguments where it has the same tool, else under the name it had. Ids are replaced where the API would refuse them or has seen
them. What an agent was told by its program is the result of a call named `earlier_context`: an
`isMeta` record would hide it too, but under the user's role, and a session someone shared must not speak as the user. Nothing of
it is assistant text. Up to 0.2.1, every call
but a shell command was assistant text, which the chat showed; a session sent then stays that way until it is sent again.
