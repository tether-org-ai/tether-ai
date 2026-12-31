# Cursor: sessions, accounts and CLI/desktop relation

## Summary

- Desktop (Cursor 3.34.14, VS Code 1.147.0) keeps agent chats in `~/.config/Cursor/User/globalStorage/state.vscdb` (SQLite, WAL). A chat is a `composerData:<id>` row plus a content-addressed message store (`agentKv:blob:<sha256>`) that holds the real messages as JSON.
- **Since 3.35.11 the desktop app keeps its chats in `~/.grok/agent-host-daemon/sessions/<id>/`**, one folder per chat, as the CLI does in `~/.grok/agent-host`. It moves the chats of `state.vscdb` there and leaves the old copy; a new chat is only in the new store. See [the newer desktop store](#desktop-the-newer-store-2026-12-31).
- Chat-to-project linkage is `composerHeaders.workspaceId`, which equals a `workspaceStorage/<hash>` folder name (that folder has `workspace.json` with the project path), or the literal `empty-window` for chats with no folder.
- `~/.local/bin/cursor-agent` and `~/.local/bin/agent` are symlinks to `agent-host`, a 333 MB binary that prints `grok 2.0.21 ... [unified]`. It is the "Grok Build" CLI (xAI), with Cursor compatibility. It is not the old Node-based cursor-agent.
- That CLI stores everything under `~/.grok/` (not `~/.cursor`). Sessions are `~/.grok/agent-host/sessions/<uuid>/session.sqlite` (same two-table KV schema and same blob design as desktop) plus `meta.json`.
- Desktop and CLI do not share a session store on this machine: different roots, different ids, different login files. They share only the on-disk concepts: `~/.cursor/` rules, skills and `mcp.json` (CLI reads them via compat flags), and a similar `agent-transcripts/<id>/<id>.jsonl` text mirror under `projects/<slug>/` in both trees.
- Accounts: desktop login lives in `state.vscdb` `cursorAuth/*` keys (email and plan are in `cachedEmail` and `stripeMembershipType`). CLI login lives in `~/.grok/auth.json` (not read). One account per profile; no VS Code profiles exist here.
- Data here is thin: 3 desktop chats (1 with a folder, 2 in `empty-window`, 1 of those archived) plus a draft, and 1 CLI session whose turn failed. Anything not seen is marked TBV.
- Biggest risks: the legacy desktop schema (`conversationMap`, `bubbleId` text) was not observed; the protobuf layout is read without a `.proto` file; the newer desktop store has been seen on one machine, with two chats.

## Environment inspected

| Item | Value |
|---|---|
| OS | Linux 7.0.0-44-generic, user home `/home/<user>` |
| Date of inspection | 2026-12-13 (machine clock) |
| Desktop | deb `cursor` 3.34.14-1797029231, `/usr/share/cursor`, `product.json`: version 3.34.14, vscodeVersion 1.147.0, commit `7150af14`, date 2026-12-11, dataFolderName `.cursor` |
| CLI | `~/.local/bin/cursor-agent` -> `agent-host`; `agent` -> `~/.grok/bin/agent`; both report `grok 2.0.21 (87734434fd21, public 1.0.112) [unified]`; binary in `~/.grok/downloads/agent-host-2.0.21-linux-x86_64` |
| Desktop-bundled worker CLI | `~/.config/Cursor/User/globalStorage/anysphere.cursor-agent-worker/agent-cli/.local/share/cursor-agent/versions/2026.12.10-bbb5732/` (494 MB, Node bundle, not executed) |
| Running processes at inspection | No Cursor, grok or agent-host process (only ssh-agent and an unrelated app). Desktop was last closed at 16:27, CLI daemon at about 16:16 |
| SQLite tooling | `sqlite3` binary is not installed; copies were queried with `python3 -I` and `mode=ro` |

Method: all DBs were copied to a scratchpad and opened read-only. Credential files and `cursorAuth/*`, `secret://*`, `mcpOAuth.*` values were not read. A first attempt to list the key names of `~/.grok/auth.json` was blocked by the harness and not retried, so its shape is TBV.

## Data map

| Path | What | Durable or cache | Read while running? |
|---|---|---|---|
| `~/.config/Cursor/User/globalStorage/state.vscdb` (+ `-wal`, `-shm`) | Desktop global store: `composerData`, `composerConvHeaders`, `bubbleId`, `checkpointId`, `agentKv:blob`, `composerHeaders` table, `cursorAuth/*`, settings (2.2 MB) | Durable | Yes, copy db plus -wal and -shm, or open `mode=ro` |
| `~/.config/Cursor/User/workspaceStorage/<hash>/state.vscdb` + `workspace.json` | Per-folder UI state, `aiService.prompts`, layout. Its `composerHeaders` table exists but had 0 rows | Durable (UI state) | Yes |
| `~/.config/Cursor/User/workspaceStorage/empty-window/state.vscdb` | Same for windows with no folder; also customize snapshots of skills, mcps, rules | Durable | Yes |
| `~/.config/Cursor/User/globalStorage/conversation-search.db` | FTS5 index (`conversations`, `conversation_fts`) built from chats; `source` is `local` or `cloud-cache` | Cache (rebuildable) | Yes |
| `~/.config/Cursor/User/globalStorage/storage.json` | Window state, `profileAssociations`, telemetry ids (not secret-looking but identifying) | Durable | Yes |
| `~/.config/Cursor/User/globalStorage/anysphere.cursor-agent-worker/agent-cli/` | Desktop-managed copy of the old Node cursor-agent (494 MB) | Cache (re-downloadable) | Not needed |
| `~/.config/Cursor/User/globalStorage/anysphere.cursor-mcp/`, `mcp-oauth-attempts/` | MCP OAuth attempt files (sensitive, names only) | Cache | Do not read |
| `~/.config/Cursor/User/settings.json` | VS Code user settings (3 `cursor.*` keys) | Durable | Yes |
| `~/.config/Cursor/User/History/` | VS Code local file history | Cache | Yes |
| `~/.config/Cursor/Cookies`, `Local Storage/`, `Session Storage/`, `IndexedDB/`, `Local State`, `Network Persistent State`, `TransportSecurity` | Electron/Chromium secrets and state | Mixed | Never read |
| `~/.config/Cursor/Cache`, `Code Cache`, `CachedData` (47 MB), `GPUCache`, `Dawn*Cache`, `CachedExtensionVSIXs`, `CachedProfilesData`, `blob_storage`, `Crashpad`, `sentry`, `Backups`, `Dictionaries` | Disposable caches | Cache | n/a |
| `~/.config/Cursor/logs/<YYYYMMDDTHHMMSS>/` | Per-launch logs (`main.log`, `composer.log`, `mcp-server-*.log`, `window1_wb0/...`) | Rotating | Yes |
| `~/.config/Cursor/machineid` | Machine id | Durable | Avoid |
| `~/.cursor/projects/<slug>/agent-transcripts/<id>/<id>.jsonl` | Text mirror of desktop agent chats (user/assistant text only) | Durable but derived | Yes |
| `~/.cursor/projects/<slug>/{mcps,canvases}` | Per-project MCP tool descriptors (`SERVER_METADATA.json`, `STATUS.md`, `tools/`) and canvas SDK | Cache | Yes |
| `~/.cursor/projects/.agent-data-cleanup-2026-12-13` | Empty marker file (cleanup done flag, same name also in `~/.grok/agent-host/projects/`) | Marker | Yes |
| `~/.cursor/ai-tracking/ai-code-tracking.db` | Tables `ai_code_hashes`, `scored_commits`, `conversation_summaries`, `tracking_state` (all empty here) | Durable | Yes (WAL) |
| `~/.cursor/{extensions,plugins,skills-cursor,agents,sandbox-policies}`, `argv.json`, `.gitignore` | Extensions list, plugin cache, built-in skills (25 dirs), user subagents (empty), sandbox policy hash file | Mixed | Yes |
| `~/.grok/agent-host/sessions/<uuid>/` | CLI session: `session.sqlite`, `meta.json`, `usage.json`, `grok-*` small text files | Durable | Yes with care (see Concurrency) |
| `~/.grok/agent-host/data.sqlite` | CLI daemon KV: `agentHostDaemon:execConfig/announcedSkills/requestedModel:<id>` | Durable | Yes |
| `~/.grok/agent-host/projects/<slug>/agent-transcripts/<id>/<id>.jsonl` | CLI text mirror | Durable but derived | Yes |
| `~/.grok/agent-host/{session-leases,session-writers}/<id>.lock`, `daemon-*.sock(.lock)`, `daemon-logs/` | Locks, daemon socket and logs | Runtime | Yes |
| `~/.grok/agent-host/grok-mcp/mcp-auth.json`, `~/.grok/auth.json` (+ `.lock`, `.commit.lock`) | Credentials | Durable, secret | Never read |
| `~/.grok/sessions/<url-encoded-cwd>/prompt_history.jsonl` | CLI prompt history: `{timestamp, session_id, prompt, is_bash}` | Durable | Yes |
| `~/.grok/{config.toml,agent_id,agent-host-version.json,active_sessions.json,slash-mru.json,sign-in-page.json,CHANGELOG.*}` | CLI config and state | Durable | Yes (config.toml may hold MCP env, mask) |
| `~/.grok/{memory-v2,memtrace,worktrees.db,ai-tracking,process-records}` | Cross-session memory (sqlite+WAL), traces, worktree table, per-CLI AI tracking | Durable | Yes |
| `~/.grok/{runtime,downloads,bundled,marketplace-cache,plugin-data,docs,logs}` | Binaries, plugin caches, docs, `logs/unified.jsonl` (1.1 GB total for `~/.grok`) | Cache | n/a |

Not present: `~/.cursor/mcp.json`, `~/.cursor/rules/`, `~/.cursor/chats/` (old CLI store), `~/.config/Cursor/User/profiles/`, `~/.cache/*cursor*`, `~/.local/share/cursor-agent`, lowercase `~/.config/cursor`.

Slug rule for `projects/<slug>`: absolute path with the leading `/` removed and `/` replaced by `-` (`/home/<user>` becomes `home-<user>`). Chats with no folder use `empty-window`. CLI session groups under `~/.grok/sessions/` use URL-encoding of the cwd (`%2Fhome%2F<user>`).

## Sessions

### Desktop: storage

One SQLite file: `~/.config/Cursor/User/globalStorage/state.vscdb`. Journal mode `wal`, `user_version` 1. Tables:

```sql
ItemTable(key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)        -- VS Code key/value
cursorDiskKV(key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)     -- Cursor key/value
composerHeaders(composerId TEXT PRIMARY KEY, workspaceId TEXT, createdAt INTEGER,
  lastUpdatedAt INTEGER, isArchived INTEGER, isSubagent INTEGER, recency INTEGER,
  checkpointAt INTEGER, subagentTypeName TEXT, value TEXT)        -- list of chats
remoteAgentHeaders(sessionId TEXT PRIMARY KEY, hostKey TEXT, updatedAtMs INTEGER, value TEXT) -- cloud agents, 0 rows
-- indexes: (workspaceId,isSubagent,isArchived,recency), (recency,composerId), (hostKey,updatedAtMs)
```

`ItemTable['composer.composerHeaders.version']` is `<epoch-ms>-<n>` (here `...-15`). `cursorDiskKV['composer.composerHeaders.migratedToTable']` is `1`, meaning the old list in `ItemTable` was migrated into the `composerHeaders` table. Per-workspace DBs have the same four tables, all empty here; the global DB is the source of truth.

### Desktop: key families in `cursorDiskKV`

| Key pattern | Value | Meaning |
|---|---|---|
| `composerData:<composerId>` | JSON, about 4 KB, `_v` = 18 | Chat metadata and the pointer to its message store |
| `composerData:empty-state-draft` | JSON | Draft composer, not a chat; skip it (also a row in `composerHeaders`) |
| `composerConvHeaders:<composerId>:<chunk 000000>` | JSON array | Ordered bubble headers (display order) |
| `bubbleId:<composerId>:<bubbleId>` and `.../s:<n>` | JSON, `_v` set | Per-bubble UI metadata; all rich fields were empty arrays and no `text` field. Treat as legacy/UI only |
| `checkpointId:<composerId>:<uuid>` | JSON `{nonExistentFilesVersion, files[], nonExistentFiles[], newlyCreatedFolders[], activeInlineDiffs[], inlineDiffNewlyCreatedResources{files,folders}}` | Undo/checkpoint data (empty `files` here) |
| `agentKv:blob:<64-hex>` | JSON or protobuf bytes | Content-addressed blob store (sha256 key) |
| `composerRootWriterDiagnostic:<id>` | JSON `{version, predecessorVerified, rendererRootBlobIdHex, throughWriterSequence, writers[], writerInstanceId, writtenAtMs}` | Diagnostic; not needed |
| `composerTranscriptHeightTail:<id>` | JSON `{v,t,l,h,f}` | Rendering height cache; ignore |
| `slashMenuItems/v8/...` | JSON | Cache |

### Desktop: `composerData` fields (names and types)

Identity and time: `composerId` (uuid string), `createdAt`, `lastUpdatedAt`, `conversationCheckpointLastUpdatedAt`, `lastReadAtMs` (epoch ms integers). Display: `name` (title), `subtitle`. State: `status` (seen `completed`, and another 4-char value on an unused composer, probably `none`; full enum TBV), `unifiedMode` (`agent` seen), `forceMode` (`edit` seen), `isAgentic`, `isDraft`, `hasUnreadMessages`, `generatingBubbleIds[]`, `latestChatGenerationUUID`. Usage: `contextTokensUsed`, `contextTokenLimit`, `contextUsagePercent`, `usageData{}`, `promptTokenBreakdown`, `totalLinesAdded`, `totalLinesRemoved`, `addedFiles`, `removedFiles`. Links: `workspaceIdentifier{id, uri{fsPath,path,scheme,external,$mid}}`, `subComposerIds[]`, `subagentComposerIds[]`, `trackedGitRepos[]`, `todos[]`, `modelConfig{3 keys}` (model name lives here; exact keys TBV). Message pointers: `conversationState` (string, leading `~` then base64 protobuf, 573 chars here), `headerLog{chunkSize, chunkCount, count, generation}`. Legacy fields kept but empty: `fullConversationHeadersOnly[]`, `conversationMap{}`. Sensitive, do not export: `blobEncryptionKey`, `speculativeSummarizationEncryptionKey`.

### Desktop: how to list sessions

```sql
-- global state.vscdb (copy first)
SELECT composerId, workspaceId, createdAt, lastUpdatedAt, isArchived, isSubagent, recency, checkpointAt
FROM composerHeaders
WHERE composerId <> 'empty-state-draft'
ORDER BY recency DESC;
```

`composerHeaders.value` is JSON with: `type`, `composerId`, `name`, `lastUpdatedAt`, `conversationCheckpointLastUpdatedAt`, `createdAt`, `unifiedMode`, `forceMode`, `hasUnreadMessages`, `contextUsagePercent`, `totalLinesAdded`, `totalLinesRemoved`, `subtitle`, `hasBlockingPendingActions`, `hasPendingPlan`, `isDraft`, `isWorktree`, `isSpec`, `isProject`, `isBestOfNSubcomposer`, `numSubComposers`, `referencedPlans[]`, `trackedGitRepos[]`, `workspaceIdentifier{id,uri}`, `agentLocation{type,environment,status}`, `agentLocationHistory[]`. This is enough for a session list without touching blobs. Skip rows with `isSubagent = 1` for top-level lists and show them under their parent through `subagentComposerIds`.

### Desktop: how to read one session in order

1. `SELECT value FROM cursorDiskKV WHERE key = 'composerData:<id>'`, parse JSON, take `conversationState`. Strip the leading `~`, base64-decode, parse as protobuf.
2. In that message, field 1 is repeated: each occurrence is a 32-byte sha256. In order they are: system prompt blob, user-context blob, then each user and assistant message blob. Verified on a 2-turn chat: 6 blobs in the order system, user (context), user, assistant, user, assistant. Field 5 (sub-message) holds `{1: contextTokensUsed, 2: contextTokenLimit}`. Field 8 (repeated hash) and 26 (epoch ms) are other state; not needed to read messages.
3. For each hash: `SELECT value FROM cursorDiskKV WHERE key = 'agentKv:blob:' || <hex>`. A blob that starts with `{` is a JSON message.
4. Alternative ordering and timestamps: `composerConvHeaders:<id>:000000` is an array of `{bubbleId, type, grouping{isRenderable,hasText,isShortPlainText,toolDisplayComputed}, createdAt (ISO-8601 UTC string), startedAtMs?, contentHeightHint?}`. `type` 1 = user, 2 = assistant. Bubble headers outnumber messages (6 headers for 4 conversation messages: assistant turns produce two headers). Join between bubbles and blobs was not found; use the blob order for content and headers only for timestamps (TBV).
5. The text mirror `~/.cursor/projects/<slug>/agent-transcripts/<id>/<id>.jsonl` is a simpler source for text only (see below).

### Message blob (JSON) shape

```json
{ "role": "system" | "user" | "assistant",
  "content": "<string>"  |  [ { "type": "text", "text": "<...>" } ],
  "id": "<only on assistant>",
  "providerOptions": { "cursor": { ... } } }
```

- `system`: `content` is a string; `providerOptions.cursor.systemPromptFingerprint{content,mode,model,agentType,toolNames,mcp,rules,featureFlags,promptOptions,toolTags}`.
- First `user` blob (context): `content` is a big string (about 39 KB: environment, rules, skills, git status) and `providerOptions.cursor.requestContextCompleteness{rules,env,repositoryInfo,customSubagents,agentSkills,gitRepos,gitStatus,mcp,mcpFileSystem}` plus `userInfoRenderedWorkspaceFolders[]`, `userInfoPublishedCursorTools[]`. Skip it in a transcript view.
- Real `user` blob: `content` is `[{type:"text", text}]`, `providerOptions.cursor.requestId`. The text is wrapped (a `<user_query>`-style tag, TBV exact tag).
- `assistant` blob: `content` is an array of parts. Observed part types: `reasoning` (`{type, text, signature, providerOptions.cursor.modelName}`; `text` was empty, `signature` holds the opaque thinking payload) and `text`. Model name is in `providerOptions.cursor.modelName`.
- Tool calls: an `assistant` part `{type:"tool-call", toolCallId, toolName, args{}}`. A result is a message of its own: `{role:"tool", id:"<toolCallId>", content:[{type:"tool-result", toolCallId, toolName, result:"<text>", experimental_content[]}], providerOptions.cursor.highLevelToolCallResult{output|outputDigest, isError}}`. `isError` was `false` even for a missing file and for a command that exited with 3: whether a call failed is in the turn's step (below).
- Images: a `user` part `{type:"image", image:{"__type":"Uint8Array","hex":"<bytes as hex>"}, mimeType}`, followed by a text part `<image_files>…` that Cursor adds. An image under 512 pixels is dropped, with a `<system-reminder>` in its place.
- Cursor adds text parts of its own: `<system_reminder>`, `<system-reminder>`, `<image_files>`. What the person typed is the part in `<user_query>\n…\n</user_query>`.
- Desktop attachments (`images[]`, `attachedCodeChunks[]` and `attachedFolders[]` in `bubbleId`, `selectedImages` in `composerData.context`) were all empty here. TBV.

### Protobuf pieces

Read with a generic wire-format walker, without a `.proto` file, from sessions made for this purpose (see [Recorded sessions](#recorded-sessions-2026-12-29)). Unknown fields must be ignored. The CLI and the desktop app have the same layout.

**Conversation root** (`conversationState` on desktop, the `latestRootBlobIdHex` blob in the CLI):

| Field | Meaning |
|---|---|
| 1, repeated | sha256 of the message blobs the **model** gets next, in order |
| 5 | `{1: tokens used, 2: token limit, 3: breakdown by category, 4: tools}` |
| 6 | sha256 of the compaction record; only after a compaction |
| 8, repeated | sha256 of the turn blobs, in order: what the **person** sees |
| 9, 21 | folder as a `file://` URL; folder as a path |
| 10, 22, 26, 27, 39, 46, 52 | mode, client (`ide`), start in ms, time zone, flags |
| 15, 18 | files changed `{1: path, 2: {1: hash before, 2: hash after}}`; files read |
| 38, repeated | the turns' request ids |

**A compaction changes only field 1**: it becomes system prompt, context, a `[Previous conversation summary]: …` user message, and what follows. Field 8 keeps every turn, and the old message blobs stay in the store. A reader must follow field 8, not field 1.

**Turn blob:** `{1: {1: hash of the user blob, 2 (repeated): hashes of the step blobs, 3: request id, 10: message id, 17: {3: start ms, 4: end ms}, 1000: {2: model, 3: tokens}}}`.

**User blob:** `{1: text without the <user_query> tag, 2: message id, 4: mode, 25: sent at, in ms}`.

**Step blob**, exactly one of:

| Field | Step | Content |
|---|---|---|
| 1 | text | `{1: text, 2: start ms, 3: end ms}` |
| 2 | tool call | `{<kind>: {1: arguments, 2: result}, 57: toolCallId, 59: start ms, 60: end ms}` |
| 3 | thinking | `{1: text, 2: duration, 3: start ms, 4: end ms}` |

Tool kinds seen: 1 shell, 4 glob, 5 grep, 8 read, 12 edit and write, 19 sub-agent. In a result, field 1 is success and field 2 is failure (a shell command that exits with 3 has `2: {1: command, 2: folder, 3: exit code, 6: stderr}`; a missing file has `2: {1: "File not found"}`). The name, arguments and result text of a call are easier to take from the JSON messages, joined by `toolCallId`. Steps of one answer that ran in parallel are stored in the order they finished.

### Desktop: the newer store (2026-12-31)

Read from two real chats of 3.35.11, one moved from `state.vscdb` and one new, and checked against the code of the background service the app ships (`agent-host-daemon`). `~/.grok/agent-host-daemon/` has the shape of the CLI's `~/.grok/agent-host/`: `sessions/<id>/{meta.json,session.sqlite}`, `data.sqlite`, and `projects/<slug>/agent-transcripts/`. The app looks for it in the home folder whatever `GROK_HOME` says. The CLI and the app each list only their own folder, so neither shows the other's sessions.

What differs from the CLI's folders:

- `agentHost:sessionManifest` has `manifestVersion: 2`, `listHeads{turns, prompt, archives}` and `latestStructureIdHex`. `meta.json` still has `schemaVersion: 1`. `origin` is `migrated-from-renderer-cas` for a moved chat (with `agentHost:legacyMigration`) and `host-native` for a new one. There are no `grok-*` files.
- **The root is split.** The blob that `latestRootBlobIdHex` names is a 4-byte little-endian length, a JSON header of that length, and the older root without its lists:

| Header | Meaning |
|---|---|
| `version` | 1 |
| `promptPrefix[]`, `summarySlot[]` | hashes of the system prompt and context, and of the summary after a compaction |
| `body: [from, to]` | the rows `agentHost:prompt:<12 digits>` of `cursorDiskKV` that count, `to` not included; each holds the 32-byte hash of a message blob |
| `turns: [from, to]`, `lastTurn` | the same for `agentHost:turns:<12 digits>`, and the hash of the last turn, which has no row yet |
| `archives: [from, to]` | the compaction records (root field 13) |
| `structureId`, `epoch` | the hash of the whole older root, which is not stored; a counter |

Root field 1 is `promptPrefix + summarySlot + body` and field 8 is `turns + lastTurn`: this is how Cursor puts the root together itself, and Tether.ai does the same (`adapters/sdk/cursor_root.py`). The message, turn, user and step blobs are the ones described above. A turn has no field 1000, so the model is not known.

A chat can be in both stores under one id. Tether.ai lists it once, from the store where it was used last. Nothing says which user data folder a chat of the new store is from, so with several of them the chats are listed under the usual one.

Not seen: a compaction, a sub-agent, an image or a deleted chat in the new store; `agent-host-daemon-*` folders, which the app's code names for its other release channels.

### Text mirror (both desktop and CLI)

`~/.cursor/projects/<slug>/agent-transcripts/<composerId>/<composerId>.jsonl` (desktop) and `~/.grok/agent-host/projects/<slug>/agent-transcripts/<sessionId>/<sessionId>.jsonl` (CLI). One JSON object per line:

```json
{"role":"user","message":{"content":[{"type":"text","text":"<user text>"}]}}
{"role":"assistant","message":{"content":[{"type":"text","text":"<assistant text>"}]}}
{"type":"turn_ended","status":"success"}
```

Only text is mirrored: no thinking, tools, timestamps or model. The `.gitignore` in `~/.cursor` calls this folder "agent transcripts for citation". It is a lossy but easy fallback; timestamps come from the file mtime or from `composerHeaders`.

### CLI (agent-host): storage

Per session directory `~/.grok/agent-host/sessions/<uuid>/` (uuid is a UUIDv7 or client supplied):

| File | Content |
|---|---|
| `meta.json` | `{schemaVersion:1, sessionId, origin:"host-native", createdAtMs, updatedAtMs, title, isArchived, workspacePaths[], latestRootBlobIdHex}`. This is the listing index. |
| `session.sqlite` | WAL SQLite, same `ItemTable` and `cursorDiskKV` tables as desktop |
| `usage.json` | `{sessionId, updatedAt, session{inputTokens, outputTokens, cachedReadTokens, cacheCreationTokens, reasoningTokens, totalTokens, modelCalls, turnCount}, turns[{turnNumber, endedAt, turnId, ...token fields}]}`; `turnId` was prefixed `failed:` for the failed turn |
| `grok-session-model`, `grok-session-effort`, `grok-session-tally`, `grok-sandbox-profile`, `grok-last-active-at`, `grok-title-refresh`, `grok-system-prompt`, `memory-notice` | One-value text files |

`session.sqlite` `ItemTable` keys: `agentHost:sessionManifest` (`{sessionId, origin, createdAtMs, migratedBlobCount, manifestVersion:1, latestRootBlobIdHex}`), `agentHost:listingProjection` (`{title, updatedAtMs}`), `agentHost:turnModel` (`{modelId, parameters[{id,value}]}`), `agentHost:owningClientInstanceId` (`"grok-tui"` seen), `agentHost:fileCheckpointsFromFirstTurn` (`{v:1}`). `cursorDiskKV` keys: `agentKv:blob:<sha256>` only (10 here, including the empty-string hash `e3b0c442...`).

`~/.grok/agent-host/data.sqlite` (daemon-wide): `ItemTable` `agentHostDaemon:execConfig:<id>` (`{workspacePaths[], projectDir, owningClientInstanceId}`) and `agentHostDaemon:announcedSkills:<id>` (array of skill file paths); `cursorDiskKV` `agentHostDaemon:requestedModel:<id>`.

List CLI sessions: read each `sessions/*/meta.json` (cheap, no SQLite needed). Read one: `meta.json.latestRootBlobIdHex` -> `session.sqlite` `agentKv:blob:<hex>` -> protobuf field 1 hashes -> JSON message blobs, same algorithm as desktop. Verified on the one session (the root blob lists 3 hashes: system, context, user message; the model never answered because the turn failed).

Older Grok (non-unified) layout is documented in `~/.grok/docs/user-guide/17-sessions.md`: `~/.grok/sessions/<encoded-cwd>/<id>/{summary.json,updates.jsonl,chat_history.jsonl,...}`. Not present on this machine (only `prompt_history.jsonl` exists there); TBV whether it still appears for the shell route.

### Ids, ordering and timestamps

| Item | Desktop | CLI |
|---|---|---|
| Session id | `composerId`, UUID v4 string | `sessionId`, UUID (v7 per docs) |
| Message id | sha256 of blob bytes (content-addressed) | same |
| Bubble id | UUID, in `composerConvHeaders` and `bubbleId:` keys | not used |
| Order | position in root field 1 | same |
| Timestamps | epoch ms in `createdAt`, `lastUpdatedAt`, `recency`; ISO-8601 per bubble in `composerConvHeaders` | epoch ms in `meta.json`; per turn ISO in `usage.json` |
| Model | `composerData.modelConfig`, `providerOptions.cursor.modelName` on assistant parts | `grok-session-model` file, `agentHost:turnModel.modelId` |

### Project linkage

- Desktop: `composerHeaders.workspaceId` (or `composerData.workspaceIdentifier.id`) is a 32-hex string identical to the directory name in `~/.config/Cursor/User/workspaceStorage/<hash>/`. That folder's `workspace.json` is `{"folder": "file:///<abs-path>"}` (multi-root windows use `workspace` instead, TBV). `workspaceIdentifier.uri.fsPath` also gives the path directly. Value `empty-window` means no folder.
- CLI: `meta.json.workspacePaths[]` and `data.sqlite` `execConfig.workspacePaths[]`; `projectDir` names the `projects/<slug>` folder.

### Checkpoints, undo and deletion

- Desktop checkpoints: `checkpointId:<composerId>:<uuid>` rows (file snapshots) and `composerData.originalFileStates{}`, `conversationCheckpointLastUpdatedAt`, `composerHeaders.checkpointAt`. Content with real edits was not observed.
- CLI: `agentHost:fileCheckpointsFromFirstTurn`; docs also mention `rewind_points.jsonl` for the older layout.
- Deletion in the CLI (`agent sessions delete <id>`, compared before and after). Removed: `sessions/<id>/`, the same folder of each of its sub-agents, their `projects/<slug>/agent-transcripts/<id>/`, `session-leases/<id>.lock` and `grok-task-depths/<sub-agent id>`. From `data.sqlite`: `agentHostDaemon:announcedSkills:<id>`, `execConfig:<id>`, `requestedModel:<id>`, `subagentChild:<id>:<call>` and `subagentInvocation:<id>:…`, and the sub-agents' own `execConfig` and `requestedModel`. Added: an empty file `deleted-sessions/<id>`. Kept: `~/.grok/sessions/<folder>/prompt_history.jsonl` and the logs.
- Deletion on desktop: archive sets `composerHeaders.isArchived = 1` (seen on one chat); a hard delete in the UI is TBV (probably removes the `composerHeaders` row and `composerData`/`bubbleId` keys; blobs may stay because they are content-addressed). The CLI `.agent-data-cleanup-<date>` marker files suggest one-time migrations, not per-session deletion.

### Counts found

| Store | Sessions |
|---|---|
| Desktop `composerHeaders` | 4 rows: 1 draft (`empty-state-draft`), 2 chats in `empty-window` (one archived, never run: empty `composerData`), 1 real chat in the folder workspace (2 user turns, 2 assistant turns, title and subtitle set, status `completed`) |
| Desktop `~/.cursor/projects/*/agent-transcripts` | 1 transcript (the real chat) |
| CLI `~/.grok/agent-host/sessions` | 1 (one prompt, turn failed, 0 tokens) |
| `conversation-search.db` | 2 rows, both `source=local` |

## Accounts

### Desktop

- Stored in `state.vscdb` `ItemTable`, keys under `cursorAuth/`: `accessToken`, `refreshToken`, `dpopKey`, `dpopJkt` (secrets, never read), and identity/plan keys: `cachedEmail`, `cachedSignUpType`, `stripeMembershipType` (plan: free, pro, etc.; value domain TBV), `stripeMembershipAuthId`, `cachedScopedProfile`, `storedServerBackendUrl`.
- Non-secret identity candidates for an adapter: `cursorAuth/cachedEmail` (email), `cursorAuth/stripeMembershipType` (plan), `cursorAuth/cachedSignUpType` (auth provider type). Values were not printed in this research.
- Other keys that carry an auth id (not shown): `cursor.agentHost.daemonGateMirror` and `cursor.agentsWindow.gateMirror` both hold `{authId: "<provider>|user_<id>", ...}`; `cursor/lastVisibleTeams`, `cursor.agentsWindow.requestAccount`, `glass.lastSign...`.
- `cursorai/donotchange/newPrivacyMode2` holds `{"privacyMode": "PRIVACY_MODE_..."}` (a privacy enum); useful as a non-secret flag.
- Also secret: three `secret://{"extensionId":...}` rows (VS Code extension secret storage, encrypted with Electron `safeStorage`/keyring), `mcpOAuth.*` rows (MCP OAuth state).
- Switching account: `cachedEmail`, `stripeMembershipAuthId` and the `authId` in the two gate mirrors change; tokens are rewritten. `storage.json` `telemetry.machineId` and `machineid` do not change. An adapter can detect a switch by recording `cachedEmail` plus `stripeMembershipAuthId` per scan.
- Profiles: `~/.config/Cursor/User/profiles/` does not exist; `storage.json` has `profileAssociations` (VS Code profile mapping, default profile only). `CachedProfilesData` exists (cache). Multiple accounts therefore need either a second `--user-data-dir` (another full copy of this tree, found by `ps` args or a custom path, not discoverable from disk alone) or logging out and in. Chats are not tagged with an account id in anything seen (`composerHeaders` has no account column), so past chats cannot be attributed to an account after a switch (TBV: `agentLocation`/`requestAccount` may help).

### CLI

- Login file: `~/.grok/auth.json` (1558 bytes, mode 0600, with `.lock` and `.commit.lock`). Its shape was not read. Docs: it holds cached OAuth2/API credentials; sign-in goes through `auth.x.ai`; Cursor login and a SuperGrok route also exist (see `02-authentication.md`). `~/.grok/agent-host/grok-mcp/mcp-auth.json` holds MCP OAuth tokens (docs also name `~/.grok/mcp_credentials.json`, absent here).
- `agent whoami [--format json]`, `agent about` and `agent team` print the account; not run (they may contact the network or start a daemon). An adapter that wants the account must run `agent whoami --format json` itself, or read non-secret fields from the daemon, TBV.
- `~/.grok/agent_id` is a 36-char install id; `~/.grok/sign-in-page.json` is `{"page":"cursor"}`, so the sign-in page chosen was the Cursor one (suggests a Cursor login, but this is not proof; TBV).
- Switching: `agent login` replaces the cached session; `agent logout` clears it; `agent team switch` changes the team. `GROK_HOME` env var relocates the whole tree, which is the CLI's way to hold several accounts.

## CLI and desktop

Facts, each with evidence:

| Question | Answer | Evidence |
|---|---|---|
| What is `cursor-agent`? | Symlink to `agent-host`; `agent` is a symlink to `~/.grok/bin/agent`. Both are the same 332,865,880-byte binary | `ls -laL ~/.local/bin`; `--version` prints `grok 2.0.21 (87734434fd21, public 1.0.112) [unified]`; `agent --help` prints `Grok Build TUI` |
| What does "unified" mean? | The update channel: `~/.grok/config.toml` has `[cli] channel = "unified"`, `binary = "agent-host"`, sources `x.ai/cli/unified`. One binary unifies the old Grok CLI and the Cursor CLI | `config.toml`, `agent-host-version.json` `{version:"2.0.21"}`, `unified-install-counted` |
| Separate product from desktop agent? | Yes in storage and login; the desktop ships its own copy of the older Node `cursor-agent` (`2026.12.10-bbb5732`) as a worker, and `/usr/share/cursor/bin/grok-build` is only a VS Code style launcher script | file listing above |
| Update mechanism | CLI: `agent update`, a `~/.grok/downloads/agent-host-<ver>-linux-x86_64` download, check state in `agent-host-version.json`. Desktop: deb package; also an `AgentHostUpdater` polling `downloads.cursor.com/agent-host-harness/channels/stable/latest.json` every 300 s, installing to `~/.config/Cursor/agent-harness` (dir not created yet) | `~/.config/Cursor/logs/<ts>/sharedprocess.log` |
| Shared session store? | No. Desktop: `state.vscdb`, since 3.35.11 `~/.grok/agent-host-daemon/sessions`. CLI: `~/.grok/agent-host/sessions`. Different ids | Both stores inspected; the desktop log `LocalAgentStorage: Scanned 1 recent databases ... found 0 agent headers` shows it scans for local agent DBs but found none from the CLI |
| Same data design? | Yes: both use `ItemTable`/`cursorDiskKV`, `agentKv:blob:<sha256>` JSON message blobs and a protobuf root blob. This is the Cursor "agent" format that the desktop uses when its agent-host is on | Schemas above |
| Does desktop use agent-host? | Not on 2026-12-13 (desktop log: `cursor_agent_host gate is disabled`). Since 2026-12-31 it does, with a service and a folder of its own | `CursorAgentHostEnablementService` log line |
| Can a session be resumed across them? | CLI docs say `agent --resume <id>` also finds "a session an earlier Grok or the Cursor CLI saved" in the same folder; the unified build can import sessions with `features.unified_session_import`. Desktop chats are not in the CLI list. No evidence of desktop reading CLI sessions | `17-sessions.md`, `26-config-reference.md` |
| Shared login? | No file in common. CLI config says a Cursor login can be used (`CURSOR_AUTH_TOKEN`, `sign_in_chooser`), but the token is stored in `~/.grok/auth.json`, not in `state.vscdb` | docs, file layout |
| Shared MCP, rules, skills? | Partly. CLI reads `~/.cursor/mcp.json`, `<project>/.cursor/mcp.json`, `.cursor/rules/`, `.cursorrules`, `.cursor/skills`, commands and hooks when the `[compat.cursor]` flags are on (default yes). It also reads `~/.claude/...`. Config precedence for MCP: `config.toml` > Claude > Cursor > `.mcp.json` | `12-project-rules.md`, `07-mcp-servers.md`, `08-skills.md`, `26-config-reference.md` |
| Other CLI subcommands relevant | `sessions list/search/delete`, `export` (session to Markdown), `usage`, `inspect` (shows discovered config), `mcp list/add/enable/disable`, `persist`, `worker` (runs as a Cursor private worker), `cloud` | `agent --help` and subcommand help only |

Desktop AI usage also shows up in the CLI-style tracking DB `~/.cursor/ai-tracking/ai-code-tracking.db` and `~/.grok/ai-tracking/ai-code-tracking.db` (separate files, same schema family).

## MCP, rules and skills

**What Tether.ai writes** (the two Cursor agents alike): `mcpServers` in `~/.cursor/mcp.json` or a project's
`.cursor/mcp.json`, and skills under `.cursor/skills`. A server is written as Cursor documents it (`type: "stdio"` with
`command`, `args`, `env`; `url` and `headers` for a remote one, with `type: "sse"` for the older kind; checked against
Cursor's docs on 2026-12-30, not in the running app). No switch for a server is documented, so none can be switched off.
`~/.claude.json` and the CLI's `config.toml`, which the CLI also reads, are not written for Cursor.

### Where MCP servers come from on this machine

| Source | Path | Notes |
|---|---|---|
| Desktop user/project `mcp.json` | `~/.cursor/mcp.json`, `<project>/.cursor/mcp.json` | Not present on this machine. Standard Cursor shape: `{"mcpServers": {"<name>": {"command","args","env"} | {"url","headers"}}}` (from docs and general knowledge; not seen locally, TBV) |
| Claude plugins (imported) | `~/.claude/plugins/cache/<marketplace>/<plugin>/<ver>/...` | 4 servers found via this route: context7, github, playwright, serena. Desktop labels them `plugin-<plugin>-<server>` |
| Built-in | `cursor-origin`, `cursor-ide-browser`, `cursor-app-control` | Listed under `~/.cursor/projects/<slug>/mcps/` |
| Customize snapshot | `workspaceStorage/empty-window/state.vscdb` `ItemTable['workbench.customize.primitiveSourceSnapshot.mcps.v3']` | `{lastWrittenAt, authorshipVersion, descriptors[{id, kind:"mcp", name, filePath, scope:"plugin"|"user", sourceLabel, isWorkspaceViewable}]}`. 6 descriptors. Same keys exist for `skills.v3` (25), `rules.v3` (0), `commands.v3` (0), `subagents.v3` |
| CLI | `~/.grok/config.toml` `[mcp_servers.<name>]`, `.grok/config.toml`, plus compat sources above | No `[mcp_servers]` in the config here. Enable/disable: `agent mcp enable|disable`, stored in `disabled_mcp_servers` and `[mcp_servers.<name>].enabled` |

Per-project MCP descriptors written by desktop: `~/.cursor/projects/<slug>/mcps/<identifier>/SERVER_METADATA.json`, `STATUS.md` (appears when the server errors or needs auth), `INSTRUCTIONS.md`, `tools/*.json`. These show the server list per project without parsing configs.

Enabled or disabled on desktop is not recorded in a file seen here; MCP toggle state is probably in `ItemTable` (`anysphere.cursor-mcp`, 513 bytes) TBV. Server status from logs: `~/.config/Cursor/logs/<ts>/window1_wb0/mcp-server-*.workbench.log` (`connected`, `statusType` = `error` or `needsAuth` seen).

Secret handling: `env` and `headers` in `mcp.json` and `config.toml` can hold tokens; mask all values, show keys only. OAuth tokens sit in `ItemTable` `mcpOAuth.*` (desktop), `~/.config/Cursor/User/globalStorage/mcp-oauth-attempts/*.json` and `~/.grok/agent-host/grok-mcp/mcp-auth.json` (CLI); never read.

### Rules, skills, commands

| Kind | Desktop | CLI (also reads Cursor and Claude paths) |
|---|---|---|
| Rules | `.cursor/rules/*.mdc` (frontmatter), `.cursorrules`, `~/.cursor/rules` (none present), `AGENTS.md` | `AGENTS.md` / `CLAUDE.md`, `.grok/rules/*.md`, `~/.grok/rules`, `.cursor/rules/*.mdc` |
| Skills | `~/.cursor/skills-cursor/<name>/SKILL.md` (Cursor built-in, 25 dirs here), user skills `~/.cursor/skills`, also reads `~/.claude/skills` and plugin skills (25 descriptors seen) | `.grok/skills`, `.agents`, `.claude`, `.cursor` skills dirs at user, repo and cwd levels |
| Commands | `.cursor/commands/*.md` | `commands/*.md` in the same four roots |
| Subagents | `~/.cursor/agents/` (empty) | `.grok/agents/`, compat Cursor agents |
| Plugins | `~/.cursor/plugins/{local,marketplaces}` (empty here) | `~/.grok/marketplace-cache`, `~/.grok/plugin-data/user/<id>` |
| Hooks | `cursorHooks/lastDiskHooksLoadHadHooks` flag in workspace DB | `.grok/hooks`; Cursor hook events honoured under compat |

## Concurrency and safety

- All state DBs are SQLite in WAL mode (`pragma journal_mode` returned `wal` for `state.vscdb`, `data.sqlite`, `session.sqlite`). While the app runs, the newest rows can be only in `-wal`. Copy the `.db`, `-wal` and `-shm` together, or open with `mode=ro` (needs write access to the directory for the shm file) or `immutable=1` on a copied snapshot. Never `VACUUM` or checkpoint the live file.
- Desktop writes `state.vscdb` continuously while open (mtime changed during the research window at 16:27). The WAL was empty after exit; the live file was safe to copy.
- Lock files (names only): `~/.grok/auth.json.lock`, `auth.json.commit.lock`, `active_sessions.lock`, `managed_config.lock`, `agent-host/session-leases/<id>.lock`, `agent-host/session-writers/<id>.lock`, `agent-host/daemon-<pid>.sock.lock`, `agent-host/remote-control.lock`, `sessions/<id>/usage.json.lock`, `grok-last-active-at.lock`. A lease or writer lock present means a live process owns the session. An adapter should treat these as read-only hints and never take them.
- `active_sessions.json` lists live CLI sessions (empty array here). `agent-host/daemon-<pid>.sock` is a Unix socket for the daemon; do not connect.
- Do not run `agent sessions list`, `agent about`, `agent whoami`, `agent inspect` or `agent du` from an adapter without checking first: the CLI may start a leader and daemon, write logs and contact the network.
- Processes: none of `cursor`, `grok`, `agent-host`, `cursor-agent` were running. An adapter can detect desktop by the Electron `cursor` process (`ps -eo comm`) and the CLI by `agent-host` plus the `daemon-<pid>.sock` file.
- Safe to read while running (read-only copy): `composerHeaders`, `composerData`, `agentKv:blob`, `meta.json`, `usage.json`, `agent-transcripts/*.jsonl`. Unsafe or pointless: anything credential-like, `Cookies`, `Local Storage`.

## Version signals

| Signal | Location | Value seen |
|---|---|---|
| Desktop app version | `/usr/share/cursor/resources/app/product.json` `.version`, `dpkg -l cursor` | 3.34.14 |
| VS Code base | `product.json` `.vscodeVersion` | 1.147.0 |
| Build commit | `product.json` `.commit`; `state.vscdb` `perf/lastRunningCommit` (last run) | `7150af14...` |
| Composer data version | `composerData._v` | 18 |
| Composer header list version | `ItemTable['composer.composerHeaders.version']` | `<epoch-ms>-15` |
| Header migration | `cursorDiskKV['composer.composerHeaders.migratedToTable']` | 1 |
| Header chunk format | `composerData.headerLog{chunkSize,chunkCount,count,generation}` | present |
| Bubble record version | `bubbleId` JSON `_v` | numeric |
| Root writer diag | `composerRootWriterDiagnostic.version` | numeric |
| CLI version | `agent --version`; `~/.grok/agent-host-version.json` `.version` | 2.0.21 |
| CLI session schema | `meta.json.schemaVersion`; `agentHost:sessionManifest.manifestVersion` | 1; 1 |
| Session origin | `meta.json.origin` | `host-native` (other values TBV) |
| SQLite `user_version` | `pragma user_version` | 1 on all session/state DBs |
| Desktop-bundled worker CLI | folder name under `.../cursor-agent/versions/` | `2026.12.10-bbb5732` |

Gate an adapter on: desktop `composerData._v` and presence of `agentKv:blob` plus `conversationState`; CLI `meta.json.schemaVersion`. If `conversationState` is empty but `conversationMap` is non-empty, switch to the legacy reader (TBV: not observed). Unknown `_v` or `schemaVersion` values should degrade to a list-only view.

## What an adapter should do (read-only v0.1)

1. Detect installs: `~/.config/Cursor/User/globalStorage/state.vscdb` (desktop), `~/.grok/agent-host/sessions` (CLI), `product.json` and `agent --version` output (read from `~/.grok/agent-host-version.json` instead of running the binary).
2. Snapshot: copy each DB with its `-wal` and `-shm` into a temp dir, open `mode=ro`. Never write to the user's folders.
3. List desktop sessions from `composerHeaders` (skip drafts and `isSubagent=1`); map `workspaceId` to a folder through `workspaceStorage/<id>/workspace.json` (`folder` URI), with `empty-window` as "no project".
4. List CLI sessions from `sessions/*/meta.json` (`title`, `workspacePaths`, `updatedAtMs`, `isArchived`).
5. Read a session: decode root protobuf field 1 into hashes, fetch `agentKv:blob:<hex>`, keep JSON blobs only, hide `system` and the first big `user` context blob, show `user`/`assistant` text parts, show `reasoning` parts as "thinking" (do not decode `signature`). If decoding fails, fall back to the `agent-transcripts` JSONL.
6. Never output `composerData.blobEncryptionKey`, `speculativeSummarizationEncryptionKey`, `cursorAuth/*` (except `cachedEmail` and `stripeMembershipType` as account labels), `secret://*`, `mcpOAuth.*`, `auth.json`, `mcp-auth.json`.
7. Treat desktop and CLI as separate sources with separate id spaces (prefix ids `cursor-desktop:` and `cursor-cli:`); do not merge by id.
8. Account label: desktop from `cachedEmail` and `stripeMembershipType`; CLI from the output of `agent whoami --format json` only if the user allows running it, otherwise "unknown".
9. MCP and skills: read `~/.cursor/projects/<slug>/mcps/*/SERVER_METADATA.json` and `STATUS.md`, `~/.cursor/mcp.json` and `<project>/.cursor/mcp.json` if present (mask `env` and `headers` values), `~/.cursor/skills-cursor`, `.cursor/rules`, and the customize snapshots in `workspaceStorage/empty-window/state.vscdb`.
10. Be tolerant: unknown fields ignored, missing tables mean "feature not present", errors per session not per scan.

## Recorded sessions (2026-12-29)

CLI 2.0.21 in a container without a network, with an empty home of its own and a scripted model on `127.0.0.1` (`[model.<name>] base_url` in `config.toml`). No login and no quota were used. Recorded: a plain answer with thinking; a session with read, edit, glob, shell, write and grep, continued later; a failed command and a missing file; a sub-agent; a to-do list; an image; a second model; a fork; a compaction.

- A **sub-agent** is a session folder of its own, without a `title` in `meta.json`. `agent sessions list` leaves it out. The parent is in `data.sqlite`: `agentHostDaemon:subagentChild:<parent id>:<call id>` holds the child's id.
- A **fork** (`--fork-session`) has `origin: "migrated-from-renderer-cas"`, a new id, and the same blobs.
- `agent -r <id>` continues a session. When it is reopened, the CLI adds a `<system_reminder>` user message.
- A session without a system prompt gets one when it is continued.
- In these runs (`agent -p`) only the sub-agent got a text mirror under `projects/<slug>/agent-transcripts/`. The CLI's mirror is no fallback for reading.

## Spike: writing a session (23.3)

### Cursor CLI: go (2026-12-30, CLI 2.0.21)

Sessions written by hand into a throwaway `GROK_HOME` in the container, with no network and a scripted model. Each was
listed by `agent sessions list`, and continued with `agent -r <id>`: the model received exactly the history that root
field 1 lists, including a tool call under the name of another agent's tool and a picture.

What a written session needs:

| Where | What | Without it |
|---|---|---|
| `sessions/<id>/meta.json` | the record described above, `latestRootBlobIdHex` naming the root | the session is not listed |
| `session.sqlite` `cursorDiskKV` | the message blobs, the root, and for every turn a turn blob with its user and step blobs (root field 8) | it continues, but `agent export` says it has no conversation and the screen shows none |
| `session.sqlite` `ItemTable` | `agentHost:sessionManifest`, `agentHost:listingProjection`, `agentHost:owningClientInstanceId` (`"grok-tui"`) | |
| `agent-host/data.sqlite` `ItemTable` | `agentHostDaemon:execConfig:<id>` = `{workspacePaths, projectDir, owningClientInstanceId}` | the CLI says its service has no record that it owns the session, and **denies every tool** |

Every turn needs a user blob. With one turn that has none, the CLI loads nothing of the session ("the session
checkpoint contains an empty reference to a required user message record"), so a reply that was kept or carried over
without its prompt gets an empty one (an id and `4: 1`). Tether.ai shows no message for it.

The sessions its writer makes (a transfer, a fork with a trimmed output and a removed turn, a pruned fork, a rename, a
delete) were then read by the CLI in the same way: listed, exported, continued with tools, and opened on the screen.

A step for a tool may be only its call id (field 57) and times: the CLI shows it as a tool without a name. `-s <id>` does
not open a written session; `-r <id>` does. The screen was opened with `--trust`, the folder having been new.

Not tried: the real CLI signed in (🧑), a newer version.

### Cursor desktop: stopped at the login

Tried on 2026-12-30 with 3.35.11 in a separate, empty data folder. The app opens on a "Log In / Sign Up" screen and shows
no chat before a sign-in, so nothing could be judged. Copying the login of the real folder was not done: it is a token.

Still to do, with a person signed in to that folder: is a written chat listed, opened and continued, and does the open app
write over the change? The test has to be made in the newer store, with a root of the newer form. Until then Tether.ai offers no writes for Cursor's chats; they can be handed off.

## Unverified (TBV) and open questions

1. Legacy desktop message format (`conversationMap`, `fullConversationHeadersOnly`, `bubbleId` with `text`, `toolFormerData`): not observed; this install only has the new blob format. Older Cursor builds may need a second reader.
2. Tool calls, results and images: settled for the CLI ([Recorded sessions](#recorded-sessions-2026-12-29)). Tool calls are settled for the desktop app too, from its newer store. No desktop chat with an attachment has been seen.
3. How a desktop bubble (`composerConvHeaders.bubbleId`) maps to a message blob. The counts agree with the turns' steps (2 turns of one user message, one thinking step and one text step make 6), so reading does not need it.
4. Settled: the desktop app stores its chats under `~/.grok/agent-host-daemon` ([the newer store](#desktop-the-newer-store-2026-12-31)).
5. Exact `status` enum, `unifiedMode` values, `agentLocation.type` values, `origin` values other than `host-native`, `stripeMembershipType` domain.
6. CLI account shape (`auth.json` was not read), whether this CLI login is a Cursor login or an xAI login, and whether `agent whoami` is safe to run from an adapter.
7. Hard-delete behavior on desktop (which keys vanish).
8. Multi-root workspaces (`workspace.json` with `workspace` key), remote (SSH) workspaces, worktree chats (`isWorktree`), cloud agents (`remoteAgentHeaders`, `conversation-search.db` `source='cloud-cache'`).
9. MCP enable/disable state on desktop (likely `ItemTable['anysphere.cursor-mcp']` or settings), and the shape of `~/.cursor/mcp.json` here (file does not exist).
10. Whether a custom `--user-data-dir` or `GROK_HOME` is in use on other machines; the only discovery route is process args or env at run time.
