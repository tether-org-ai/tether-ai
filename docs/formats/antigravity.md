# Antigravity: sessions, accounts and CLI/desktop relation

Reverse-engineered on one Linux machine, read-only, on 2026-12-13. Everything below is evidence from files, `--help` output, logs and a schema-less protobuf decode. Items not proven are marked TBV (to be verified). Paths use `~`; ids are shortened to 8 chars; no real prompts, code or emails appear here.

## Summary

- Antigravity here is **2.x, not a VS Code fork**: desktop app `2.39.0` is an Electron "agentic desktop" hub (no `state.vscdb`, no `workspaceStorage`, no `User/`). CLI `agy` is `1.5.30`.
- Desktop and CLI run the **same Go "language server" engine** with different `app_data_dir`s: `~/.gemini/antigravity` (desktop) and `~/.gemini/antigravity-cli` (CLI).
- One conversation = one **SQLite file** `<app_dir>/conversations/<uuid>.db` (WAL mode, plain protobuf blobs, not encrypted, not compressed). Older `.pb` format is gone except an opaque `implicit/*.pb`.
- A **plain JSONL transcript** is also written per conversation at `<app_dir>/brain/<uuid>/.system_generated/logs/transcript.jsonl` (roles, tool calls, token counts). This is the easiest way to read messages.
- A per-app **`conversation_summaries.db`** (SQLite + FTS5) gives title, preview, step count, timestamps, workspace URIs, project id, status: enough for v0.1 session lists.
- Projects live in shared `~/.gemini/config/projects/<id>.json`; the CLI's cwd-based sessions use `default-cli-project`.
- Login is one Google account, token in the OS keyring, shared by desktop and CLI; no email appears in session files. Multi-account exists in the CLI (`AGY_ACCOUNT`), TBV.
- Found: 2 conversations (1 desktop, 1 CLI); the CLI summary db also lists the desktop one.

## Environment inspected

| Item | Value | Evidence |
|---|---|---|
| OS | Linux 7.x, GNOME keyring present (`~/.local/share/keyrings/login.keyring`) | `ls` |
| Desktop app | `~/Applications/antigravity/Antigravity-x64/` (539 MB, user-local install, not `/opt`) | `.desktop` Exec line |
| Desktop version | `2.39.0` ("Antigravity - Agentic Desktop Application"), Electron `44.9.1` | `resources/app.asar` `package.json` header read; `version` file |
| Bundled engine | `resources/bin/language_server` (Go, 245 MB), reports `2.39.0` | `--help`, `language_server.log` |
| Updater | `app-update.yml`: provider `generic`, a Cloud Run "antigravity-hub-auto-updater" manifest URL, cache dir `antigravity-updater` | file |
| Launcher | `~/.local/share/applications/antigravity.desktop` | file |
| CLI | `~/.local/bin/agy`, ELF x86-64, 345 MB, stripped Go binary, `agy --version` = `1.5.30` | `file`, `--version` |
| Other dirs | `~/.config/Antigravity` (23 MB), `~/.config/antigravity` (1 file), `~/.cache/antigravity` (rg binary, staging), `~/.gemini/{antigravity,antigravity-cli,config}` | `du`, `ls` |
| Not present | `~/.antigravity*`, `~/.local/share/*ntigravity*`, `~/.gemini/GEMINI.md`, `~/.gemini/extensions`, `~/.agents` | `ls` |
| Running processes | none at inspection time (checked by name) | `ps` |
| Sample size | 1 desktop conversation (92 steps), 1 CLI conversation (5 steps). Findings on rarely-seen step types are therefore thin. | counts |

Important correction to the starting assumption: `~/.gemini/antigravity/conversations/*.pb` and an "IDE (VS Code) fork" layout were not found. The desktop main log says `~/.gemini/antigravity not found — user was not migrated` for an "IDE Wizard", which implies a separate older Antigravity IDE product (`app_data_dir` default `antigravity-ide`) that this machine never had. TBV on machines migrated from the IDE.

## Data map

Sizes are from this machine. "Live read" = safe to read while the app runs (still prefer copying, see Concurrency).

| Path | What | Durable or cache | Read while running? |
|---|---|---|---|
| `~/.gemini/antigravity/conversations/<id>.db` | Desktop conversation (SQLite, WAL, 2.7 MB for 92 steps) | Durable | Copy db+wal+shm first |
| `~/.gemini/antigravity/conversation_summaries.db` | Desktop session index + FTS (94 KB) | Cache-like (rebuildable by "summary reconcile") | Copy first |
| `~/.gemini/antigravity/agyhub_summaries_proto.pb` | Protobuf snapshot of summaries (800 B, same shape as `raw_summary`) | Cache | Yes (small, rewritten) |
| `~/.gemini/antigravity/brain/<id>/` | Per-conversation workdir: `scratch/`, `.user_uploaded/`, `.system_generated/{logs,steps}` | Durable | Yes (append) |
| `.../brain/<id>/.system_generated/logs/transcript.jsonl` | Readable transcript, long fields truncated | Durable | Yes |
| `.../logs/transcript_full.jsonl` | Same, untruncated (770 KB vs 210 KB) | Durable | Yes |
| `.../logs/chunks/{transcript,transcript_full}/0000000N.jsonl` | The same lines re-split into 100 KiB shards | Derived | Yes |
| `.../.system_generated/steps/<n>/output.txt` | Full tool output for steps whose transcript `content` is truncated | Durable | Yes |
| `~/.gemini/antigravity/annotations/<id>.pbtxt` | Text-proto user metadata: `title`, `last_user_view_time`, `permission_preset` | Durable | Yes |
| `~/.gemini/antigravity/presence/<id>.lock` | Zero-byte marker, name = conversation id; stale ones persist after exit | Cache | Yes |
| `~/.gemini/antigravity/daemon/hub_<port>.json` | Engine discovery file: `pid`, `httpsPort`, `httpPort`, `lsVersion`, `csrfToken` (secret, never read/log) | Runtime | Do not read |
| `~/.gemini/antigravity/antigravity_state.pbtxt` | Onboarding and migration state, `installation_uuid` | Durable | Yes |
| `~/.gemini/antigravity/installation_id` | 36-char uuid | Durable | Yes |
| `~/.gemini/antigravity/{builtin,bin,lib,cache,crashes,plugin_data,sidecar_data}` | Shipped skills/plugins (`builtin/.manifest`, `.checksum`), `agentapi` helper, node sidecar SDK, marketplace cache, crash logs, swarm sidecar data | Cache/boilerplate | Yes |
| `~/.gemini/antigravity-cli/conversations/<id>.db` | CLI conversation (same schema) | Durable | Copy first |
| `~/.gemini/antigravity-cli/conversation_summaries.db` | CLI index (also contains rows for desktop conversations) | Cache-like | Copy first |
| `~/.gemini/antigravity-cli/jetbox_summaries_proto.pb` | CLI summaries snapshot (388 B) | Cache | Yes |
| `~/.gemini/antigravity-cli/{brain,annotations,presence}/` | Same layout as desktop | Durable | Yes |
| `~/.gemini/antigravity-cli/implicit/<uuid>.pb` | 229-byte opaque blob, entropy 7.1 bits/byte, magic `e742fd1f`, unparseable as protobuf. Probably encrypted/compressed "user implicit trajectory". The uuid matches no conversation. | Cache | Ignore |
| `~/.gemini/antigravity-cli/settings.json` | CLI settings: keys `model`, `trustedWorkspaces[]` | Durable | Yes |
| `~/.gemini/antigravity-cli/history.jsonl` | Prompt history, one JSON per line: `display`, `timestamp` (epoch ms), `workspace`, optional `conversationId`, optional `type` | Durable (private text in `display`) | Yes |
| `~/.gemini/antigravity-cli/cache/` | `conversation_metadata.json` (Go-struct summaries incl. desktop ones), `last_conversations.json` (cwd to last conversation id), `default_project_id.txt`, `onboarding.json`, `marketplaces/` | Cache | Yes |
| `~/.gemini/antigravity-cli/{log/cli-<ts>.log, cli.log}` | Per-run log; `cli.log` is a symlink to latest. Contains prompt text and email. | Cache, private | Do not mine |
| `~/.gemini/antigravity-cli/jetski_state.pbtxt`, `installation_id`, `updater/`, `last_check.timestamp` | State, install uuid, update lock and `update_status.json` | Durable/runtime | Yes |
| `~/.gemini/antigravity-cli/mcp/<server>/` | Cached MCP tool listings/instructions (JSON, md) per server | Cache | Yes |
| `~/.gemini/config/config.json` | Shared settings (mode 600): `plugins.*`, `sidecars.*`, `userSettings.{autoExecutionPolicy, enableTerminalSandbox, permissionPreset, themeMode, remoteControlHostname,...}` | Durable | Yes |
| `~/.gemini/config/mcp_config.json` | Shared MCP servers | Durable | Yes |
| `~/.gemini/config/projects/<project_id>.json` | Project definitions (see Sessions) | Durable | Yes |
| `~/.gemini/config/{plugins,sidecars,node_modules,.migrated}` | Plugins, sidecars, SDK, migration marker | Durable | Yes |
| `~/.config/Antigravity/` | Electron user data (Chromium boilerplate): `Cache`, `Code Cache`, `GPUCache`, `Dawn*`, `Crashpad`, `DIPS`, `Network Persistent State`, `TransportSecurity`, `Trust Tokens`, `Shared Dictionary`, `blob_storage`, `Dictionaries`, `Partitions/hub-browser-anonymous` | Cache | Do not read |
| `~/.config/Antigravity/{Cookies, Local Storage, Session Storage}` | Chromium web storage (may hold auth/web state) | Sensitive | Never read |
| `~/.config/Antigravity/app_storage.json` | Antigravity-specific UI state (1 KB JSON). Key names seen: `projectsOrder`, `projectsGroupBy`, `lastCreatedProjectId`, `new-convo-last-selected-project`, `aux-pane-session`, `onboardingPersonaId`, `agy.onboarding.lastLoginUsername`, `agy.onboarding.lastLoginIsGcpTos`, many `enable-*` flags | Durable-ish | Yes: only `agy.onboarding.lastLoginUsername` is read |
| `~/.config/Antigravity/{window_state.json, Preferences, Local State}` | Window geometry; Electron prefs | Cache | Yes |
| `~/.config/Antigravity/logs/{main.log,language_server.log}` | Electron and engine logs (versions, spawn args, auth events) | Cache | Yes, but may contain paths/emails |
| `~/.config/Antigravity/bin/agy-node` | Shell shim: `ELECTRON_RUN_AS_NODE=1 exec <app>/antigravity "$@"` | Boilerplate | Yes |
| `~/.config/Antigravity/Singleton{Lock,Cookie,Socket}` | Chromium single-instance symlinks (`SingletonLock` target is `<hostname>-<pid>`) | Runtime | Yes (readlink) |
| `~/.config/antigravity/credential-user-scope` | 17-byte file, lowercase dir shared by desktop engine and CLI. Content not read. | Sensitive | Do not read |
| `~/.config/antigravity/plugin-secrets.json` | Named in logs as "file-based secret storage" for plugins. Did not exist here. | Sensitive | Never read |
| `~/.cache/antigravity/{bin,staging}` | Embedded ripgrep, update staging | Cache | n/a |

## Sessions

### Storage and ids

- One conversation per file: `<app_dir>/conversations/<conversation_id>.db`, where `<conversation_id>` is a UUID. The same id names the `brain/<id>/` directory, `annotations/<id>.pbtxt` and `presence/<id>.lock`.
- `app_dir` is `~/.gemini/antigravity` (desktop, `app_data_dir=antigravity`) or `~/.gemini/antigravity-cli` (CLI). The CLI argument `--app-data-dir` defaults to `antigravity-cli`; the engine default is `antigravity-ide`. Engine flag `--gemini-dir` (default `.gemini`, relative to home) moves the whole tree.
- Files are real SQLite 3 (page size 32768, `user_version` 1, `journal_mode=wal`, auto-vacuum on). Not encrypted, not compressed. The engine logs "trajectory store manager with proto store and SQLite store", so `.pb` was the earlier store.
- `trajectory_meta`: columns `trajectory_id`, `cascade_id`, `trajectory_type`, `source`. `cascade_id` equals the file name and the conversation id; `trajectory_id` is a different uuid. Seen: `trajectory_type=4` in both; `source=1` for desktop, `source=17` for CLI (enum names unknown, TBV).

### Conversation db schema (both desktop and CLI identical)

```sql
trajectory_meta(trajectory_id text PK, cascade_id text, trajectory_type int, source int)
steps(idx int PK, step_type int, status int, has_subtrajectory numeric,
      metadata blob, error_details blob, permissions blob, task_details blob,
      render_info blob, step_payload blob, step_format int)      -- idx 0..N-1, contiguous
gen_metadata(idx int PK, data blob, size int)                    -- one row per model call (25 rows for 25 planner steps)
executor_metadata(idx int PK, data blob)                         -- 22 KB config snapshots (tools, skills, model)
trajectory_metadata_blob(id text PK DEFAULT 'main', data blob)   -- workspace uri, project id, uuids
parent_references(idx int PK, data blob)                         -- empty here (sub-agents, TBV)
battle_mode_infos(idx int PK, data blob)                         -- empty here
```

Index rows: `idx_steps_status`, `idx_steps_step_type`. In this sample `status` is `3` for all steps (DONE), `step_format` 0, `has_subtrajectory` 0, and `error_details/permissions/task_details/render_info` were NULL.

### Summaries database (`conversation_summaries.db`, `user_version` 3, `search_schema_version` 3)

```sql
conversation_summaries(
  conversation_id text PK, title text, preview text, step_count int,
  last_modified_time datetime,      -- text like '2026-12-08 11:05:21.054860331+00:00' (Go time, ns, UTC)
  workspace_uris text,              -- JSON array of "file://..." strings
  status text,                      -- e.g. 'CASCADE_RUN_STATUS_IDLE' or ''
  source text, project_id text, agent_name text,
  parent_conversation_id text, nesting_depth int,   -- sub-agent tree
  battle_id text, winning_conversation_id text,
  not_fully_idle numeric, killed numeric,
  last_user_input_time datetime,    -- '0001-01-01 00:00:00+00:00' means unset
  last_user_input_step_index int,   -- -1 means unset
  app_data_dir text,                -- 'antigravity' or 'antigravity-cli': which store owns the .db
  raw_summary blob,                 -- protobuf CascadeTrajectorySummary (see below), may be NULL
  group_id text)
conversation_parents(conversation_id PK, parent_id)       -- empty here
conversations_fts  -- FTS5: UNINDEXED conversation_id, chunk_index, chunk_first_step, chunk_last_step,
                   --   last_modified_time (ns epoch), step_count, last_step_created_at, archived,
                   --   user_step_byte_offsets, agent_step_byte_offsets;
                   -- indexed: title, workspace, project, user_body, agent_body (chunks of conversation text)
```

Observed row shape (desktop db): title 25 chars, preview 25 chars, `step_count` 92 equal to `COUNT(*)` of `steps`, `status` idle, `project_id` a uuid, `source` empty, `app_data_dir='antigravity'`. FTS holds a `chunk_index=-1` header row plus text chunk rows; `user_body`/`agent_body` therefore contain full message text (private) and give byte offsets into per-step text.

The CLI's own summaries db also contains the desktop conversation (with `app_data_dir='antigravity'`, `raw_summary` NULL, `status` empty, zero `last_user_input_time`), so for any conversation prefer the summaries db inside the owning app dir (`app_data_dir` column tells which).

### How to list sessions (v0.1)

```sql
-- open a COPY (db + -wal + -shm) read-only
SELECT conversation_id, title, preview, step_count, last_modified_time,
       workspace_uris, project_id, status, app_data_dir, parent_conversation_id
FROM conversation_summaries ORDER BY last_modified_time DESC;
```

Fallbacks if the db is missing or stale: `annotations/<id>.pbtxt` (`title:"..."`), the `agy*_summaries_proto.pb` snapshot, `cache/conversation_metadata.json` (CLI; keys `ID`, `Title`, `Preview`, `NumSteps`, `UpdatedAt`, `WorkspaceURIs`, `AppDataDir`, `ProjectID`, `AgentName`, `GroupID`, `Pinned`, `Archived`, `Internal`, `Cloud`, `PermissionPreset`, `AgentMode`), or enumerate `conversations/*.db` and read the `steps`.

### Project linkage

- Summary `workspace_uris` lists the folder(s), e.g. `["file://~/code/example"]`. CLI sessions record the launch cwd (here the home folder).
- `project_id` points to `~/.gemini/config/projects/<project_id>.json`:

```json
{"id":"c8fb9233-...","name":"example-repo",
 "projectResources":{"resources":[{"gitFolder":{"folderUri":"file://~/code/example","defaultBranch":"main"}}]},
 "permissionGrants":{"v2Migrated":true},"settings":{},"isWorkspaceOnly":false}
```

- CLI sessions without a project use `default-cli-project` (`default-cli-project.json`, name "CLI Project", no resources); `cache/default_project_id.txt` stores it. Desktop also has sidecar projects such as `swarm/swarm_board` (`"sidecar":{"sidecarId":...}`).
- **Tried on 2026-12-31 (desktop 2.39.0, a throwaway home).** The app lists a conversation under the project its database names, not under its folder. It accepts a project file it did not write, and reads it when it starts. A folder without git is `{"folderUri": ...}` in place of `gitFolder`, and `defaultBranch` can be left out. It makes the project of a folder only when a person opens it there, so a session sent to a new folder went to "CLI Project". Tether.ai now writes the project with the session.
- A conversation whose project file is gone is listed under its folder's name, so undoing a send hides nothing.
- **The app remembers the first project of a conversation**, in `conversation_summaries.db` and `agyhub_summaries_proto.pb`. Naming another one in the conversation later changes nothing. Tether.ai leaves both files alone: a conversation sent again stays where it was listed, and the preview says so.
- `cache/last_conversations.json` is a map `{ "<cwd>": "<conversation_id>" }` used by `--continue`.

### Decoding depth

Message text is readable two ways.

**A. Transcript JSONL (recommended).** `brain/<id>/.system_generated/logs/transcript.jsonl`, one JSON object per step, `step_index` matches `steps.idx` (contiguous from 0):

| `type` | `source` | other fields (types) |
|---|---|---|
| `USER_INPUT` | `USER_EXPLICIT` | `content` str |
| `PLANNER_RESPONSE` | `MODEL` | `model` str (e.g. `gemini-4-hydrogen-high`), `input_tokens`, `cache_read_tokens`, `output_tokens` int, optional `thinking` str, optional `content` str, optional `tool_calls` list of `{name:str, args:object}` |
| `GENERIC` | `MODEL` | `content` str (tool result text); optional `truncated_fields:["content"]` |
| `ERROR_MESSAGE` | `SYSTEM` | `error` str |

Common: `status` (`DONE`), `created_at` (RFC 3339 UTC, seconds precision, e.g. `2026-12-08T10:59:31Z`). `transcript.jsonl` truncates long `content` (and lists `truncated_fields`); `transcript_full.jsonl` has full text; `steps/<n>/output.txt` holds full output for truncated steps. The 5-step CLI conversation and 92-step desktop one both had a transcript. Tool-result steps carry file contents, so treat the whole file as sensitive. TBV: is the transcript written live per step or on idle (both files had mtime within seconds of the db's last write).

**B. Schema-less protobuf of `steps`.** Plain wire format (no compression). `step_payload` layout, field numbers from decoding:

| Path | Meaning (inferred) |
|---|---|
| `.1` varint | step type enum: 14 = user input, 15 = planner response, 17 = error message, 132 = generic tool step (names match transcript counts 1/25/7/59, so verified for this sample) |
| `.4` varint | status enum (3 = done) |
| `.5` msg | step metadata: `.5.1 {seconds,nanos}` created time, `.5.3` source enum, `.5.20.1`/`.5.20.4` uuids (cascade/trajectory), `.5.35` text id, `.5.4` (tool steps) copy of the tool call `{id, name, args-json}` |
| `.19` msg | user input: `.19.2` text, `.19.3.1` text (item), `.19.12/.13` embedded config snapshots (tool, hook and skill names) |
| `.20` msg | planner response: `.20.1` text (final answer), `.20.3` text (thinking), `.20.7` repeated tool call `{.1 id, .2 tool name, .3 args as JSON string}`, `.20.8` text, `.20.11` token-ish counts |
| `.24` msg | error message, `.24.3.2`/`.24.3.6` text |
| `.140` msg | generic tool step: `.140.1.{1,2}` arg name and value pairs, `.140.2.1` result text (up to 46 KB), `.140.2.6/.7` file path/uri info |
| `.158.113...` | misc classifier tag (e.g. a short enum-like name) |

User text location was confirmed by length (a known 7-char test prompt matched `.19.2` and `.19.3.1`). `gen_metadata.data` field `.1.19` is the model name, `.1.4.*` looks like token usage, `.1.20` holds `cascade_id`/`last_step_index`/`model_enum` key-value pairs (an enum placeholder like `MODEL_PLACEHOLDER_M525`). Without a `.proto`, text is reachable but field meanings are guesses; use the transcript for roles and tool calls, and the db only for counts, timestamps and fallback.

`raw_summary` (blob in summaries db, same as `*_summaries_proto.pb`): `.1` title, `.2` step count, `.3 {s,ns}` last modified, `.4` uuid, `.5` status enum, `.7 {s,ns}`, `.9.1` workspace uri, `.10 {s,ns}` last user input time, `.15.1` preview text, `.17` trajectory metadata (`.17.3`/`.17.6` uuids, `.17.7` workspace uri, `.17.18` project id), `.16/.22/.28` varints. All inferred.

### Artifacts

`brain/<id>/` contains `scratch/` (agent scratch files), `.user_uploaded/` (attachments), `.system_generated/steps/<n>/output.txt`. No markdown plan/walkthrough artifacts and no screenshots exist in either sample conversation. The CLI binary mentions `~/.gemini/antigravity/artifacts` and `brain` artifacts, so plan/task/walkthrough `.md` files and media would sit under `brain/<id>/` (TBV; known from earlier Antigravity IDE versions).

### Deletion and compaction

`agy conversations clean [id...] --older-than 30d --min-size 50MB --keep-recent N --dry-run` deletes conversations. `agy conversations compact [id...] --undo --delete-backups` shrinks idle ones and keeps pre-compact backups (backup location unknown, TBV). A complete delete should touch: `conversations/<id>.db(+wal/shm)`, `brain/<id>/`, `annotations/<id>.pbtxt`, `presence/<id>.lock`, the summaries row and FTS rows, cache entries. Tether should not delete itself in v0.1.

## Accounts

| Aspect | Finding |
|---|---|
| Account model | One signed-in Google account per machine user, auth mode `consumer` (log field), with business/enterprise paths in the binary. |
| Token storage | OS keyring (engine log: `keyringAuth: loaded token, expiry=...`). The binary falls back to a file-based token store when the keyring times out, fails, or an env var requests it; the file's location was not found (TBV). On this machine `login.keyring` exists. Token expiry on the access token was already past at CLI start; the CLI refreshed it automatically (`ChainedAuth: authenticated via keyring`). |
| Non-secret identifiers | `~/.config/Antigravity/app_storage.json` key `agy.onboarding.lastLoginUsername` (string, email-shaped, 25 chars here) and `agy.onboarding.lastLoginIsGcpTos` (bool-like). Email also appears in CLI/engine logs (`applyAuthResult: email=..., authMethod=consumer`). `onboarding.json` flags (`consumerOnboardingComplete` etc.). `installation_id` files are per app dir, not per account. |
| Credential files (do not read) | `~/.config/antigravity/credential-user-scope`, optional `plugin-secrets.json`, `Cookies`, `Local Storage`, `hub_*.json` (csrf token). |
| Multiple accounts | CLI binary contains env `AGY_ACCOUNT` with messages `matches no signed-in account; available accounts: ...`, implying several signed-in accounts and selection by env. TBV (not exercised). No Chromium profile switching, no VS Code profiles, no `--user-data-dir` was observed in the desktop spawn args. `agy login` / `agy logout` / `agy login --status` exist; `--status` was not run. |
| What changes on a switch | Unknown (TBV). Sessions are not tagged with an account: `conversation_summaries` has no account/email column and `trajectory_*` blobs carry none that was visible. Conversation data is global per `~/.gemini/<app_dir>`, not per account. Quota is per account (`agy usage`, network). |
| Desktop vs CLI login | Shared token via the same keyring and `~/.config/antigravity/`; the CLI authenticated at first start with no login step after the desktop had logged in. |
| Signed-out signal | Engine log "You are not logged into Antigravity" while no token exists. Adapters should not depend on logs; the account is the one that signed in last, signed in or not. |

## CLI and desktop

| Topic | Evidence |
|---|---|
| What `agy` is | A standalone terminal agent (TUI, print mode `-p`, stream-json, ACP server `agy acp`, `remote-control`, plugins, MCP, `models`, `usage`, `update`, `install`). Not a launcher for the desktop app. Same product code as the desktop engine (Go package names `jetski`/`cortex`; log: `Creating CLI server backend: product=antigravity`). |
| Engine | Desktop spawns `resources/bin/language_server --standalone --subclient_type hub --app_data_dir antigravity ...` and talks to it over local HTTPS/gRPC (discovery file `daemon/hub_<port>.json`). The CLI embeds the engine in-process (`Starting language server process` appears inside the `agy` log). |
| Versions | Desktop 2.39.0, CLI 1.5.30; independent release trains and updaters. |
| Update | CLI: `agy update`, background updater process, `updater/update.lock` and `update_status.json` (`{"success":true,"message":"..."}`), `last_check.timestamp`. Desktop: Electron auto-updater with generic provider. |
| Conversation store | Separate directories (`antigravity` vs `antigravity-cli`), same schema and ids (UUID v4). The CLI lists the desktop conversation (its first `ListConversations` returned 1 summary before the user did anything) and caches it in its own summaries db and `conversation_metadata.json`. Whether `agy --conversation <desktop id>` can resume it is TBV. |
| Shared | `~/.gemini/config/` (config.json, mcp_config.json, projects/, plugins/, skills, workflows), keyring login, `~/.config/antigravity/`. |
| Not shared | `conversations/`, `brain/`, summaries db, `installation_id`, `settings.json` (CLI only), history (CLI only), UI state (desktop `app_storage.json`). |
| CLI sessions in the desktop | TBV; not tested. `source` values differ (1 vs 17) so the UI can tell origins apart. |
| Process names | Desktop: `antigravity` (Electron main/renderers), `language_server`, `agy-node` sidecar via the Electron binary. CLI: `agy`. None running at inspection. |

## MCP, skills and workflows

| Item | Path and shape |
|---|---|
| MCP servers (shared) | `~/.gemini/config/mcp_config.json`: `{"mcpServers": {"<name>": {"command": "...", "args": ["..."], "env": {...}?}}}`, same shape as Claude/Cursor stdio entries. Here one stdio server launched via `uvx`. `agy mcp add [-e KEY=val] [-H "Header: v"] [-t stdio|http] <name> <commandOrUrl> [args]` writes it; `list/remove/enable/disable` exist. Remote servers are added by URL (`http`); JSON key names for them are TBV. |
| Secrets in MCP | `env` and `--header` values can hold tokens. Adapter: show key names only, mask values. |
| MCP runtime cache | `~/.gemini/antigravity-cli/mcp/<server>/*.json,md` (tool schemas/instructions). |
| Skills | User: `~/.gemini/config/skills/<name>/SKILL.md`; project: `<repo>/.agents/skills/*/SKILL.md` (also reads `.claude/skills`, `.cursor/skills`, `.gemini/skills` per binary strings, TBV); shipped: `<app_dir>/builtin/skills/<name>/` (19 dirs here, e.g. `conversations`, `run-workflow`, `plugin`). |
| Plugins | `~/.gemini/config/plugins/<name>/plugin.json` (empty here); marketplaces cached under `<app_dir>/cache/marketplaces/`; `agy plugin list/install/enable/...`. `config.json` `plugins.<name>.enabled`. |
| Workflows | `~/.gemini/config/global_workflows/*.md`, `~/.gemini/config/workflows/*.md`, manifest `~/.gemini/config/workflows.json`; project `.agents/workflows/*.md`. |
| Rules and instructions | `~/.gemini/GEMINI.md`, `~/.gemini/AGENTS.md`; project `GEMINI.md`/`AGENTS.md`/`CLAUDE.md`, `.agents/rules/*.md`, `.agents/rules.json`, `.agents/hooks.json`, `~/.gemini/antigravity-cli/hooks.json`, `.antigravityignore`. None present on this machine. TBV precedence. |
| Gemini CLI compatibility | The CLI scans `~/.gemini/extensions` and mentions `~/.gemini/settings.json`, `~/.gemini/commands/**/*.toml`; `agy plugin import` imports from gemini or claude. |

## Concurrency and safety

- Conversation and summary dbs are SQLite WAL (`journal_mode=wal`). While the engine runs, committed data may sit only in `-wal`. Copy `x.db`, `x.db-wal`, `x.db-shm` together before opening, or open with `file:...?mode=ro`; never write, checkpoint or `VACUUM` the originals.
- Files that change during a session: the conversation `.db`/`-wal`, summaries db, `transcript*.jsonl` and chunks, `steps/<n>/output.txt`, `presence/<id>.lock` (created), `annotations/*.pbtxt`, `cache/*.json`, `history.jsonl`, the `agy*_summaries_proto.pb`, logs, `last_check.timestamp`.
- Locks and runtime markers: `updater/update.lock`, `presence/<id>.lock` (zero-byte, not cleaned on exit, so existence does not prove "running"), Chromium `Singleton*` symlinks, `daemon/hub_<port>.json` with `pid` (validate the pid is alive and is `language_server`).
- Running detection: process name `antigravity`/`language_server` (desktop), `agy` (CLI), plus the `hub` discovery file. Summary `status` is `CASCADE_RUN_STATUS_IDLE` when idle (other values TBV), `not_fully_idle` flag.
- Rebuild behavior: logs show "summary store: starting background reconciliation" and `reconcile_summaries`; the engine can recreate the summaries db from conversation dbs, so Tether must never write to it.
- Never read: `Cookies`, `Local Storage`, `Session Storage`, `hub_*.json` csrf token, `credential-user-scope`, `plugin-secrets.json`, keyring items, logs (contain prompts and email).

## Version signals

| Signal | Where | Value here |
|---|---|---|
| Desktop version | `resources/app.asar` `package.json.version`, `language_server.log` ("Language server version"), `hub_*.json.lsVersion` | `2.39.0` |
| CLI version | `agy --version`, `cli-*.log` | `1.5.30` |
| Conversation db schema | `PRAGMA user_version` | `1` |
| Summaries db | `PRAGMA user_version`; `search_schema_version.version`; FTS config `version` | `3`; `3`; `4` |
| Step type enums | `steps.step_type` | 14, 15, 17, 132 seen |
| Migrations | `antigravity_state.pbtxt` / `jetski_state.pbtxt` `migrations{key:value}` (ids 3,4,5,6,8,10,11 ... COMPLETED), `migrate_convos_into_projects` | present |
| Model ids | `gen_metadata` `.1.19`, transcript `model` | `gemini-4-hydrogen-high` |
| Transcript format | keys above; no explicit version field | unversioned |

Gate the adapter on: summaries `user_version == 3` and the expected column set (use `PRAGMA table_info`), conversation db `user_version == 1`, and unknown `step_type`s mapped to "other" rather than failing.

## What an adapter should do (read-only v0.1)

1. Discover roots: `~/.gemini/antigravity` and `~/.gemini/antigravity-cli` (honor a configured override; `--gemini-dir` can relocate). Treat each as a source with `app_data_dir` = folder name.
2. Copy `conversation_summaries.db` (+wal/shm) to a temp dir, query `conversation_summaries` as above. De-duplicate rows across roots by `conversation_id`, preferring the owning root (`app_data_dir`). Convert `last_modified_time` (trim ns to micro, UTC). Map `source`: desktop vs CLI by root.
3. Project name: join `project_id` to `~/.gemini/config/projects/<id>.json` (`name`, `folderUri`); fall back to the last path segment of `workspace_uris[0]`. Show `default-cli-project` as "CLI (cwd)".
4. Fallback listing without the summaries db: glob `conversations/*.db`; title from `annotations/<id>.pbtxt`; counts from `SELECT count(*) FROM steps`; times from the first/last step `metadata` (`.5.1` seconds) or file mtime.
5. Messages: stream `brain/<id>/.system_generated/logs/transcript_full.jsonl` (or `transcript.jsonl` for a cheap preview). Map `USER_INPUT` to user, `PLANNER_RESPONSE` to assistant (with `thinking` and `tool_calls` names), `GENERIC` to tool result, `ERROR_MESSAGE` to system. Show token counts from the planner rows. Do not parse the step protobuf in v0.1.
6. MCP/skills/rules: read `~/.gemini/config/mcp_config.json` (mask env/header values), `config/skills`, `config/global_workflows`, `config/workflows`, `~/.gemini/GEMINI.md`, project `.agents/*`.
7. Accounts: report "Google account (keyring)" plus `lastLoginUsername` from `app_storage.json` (masked) as a hint only; do not touch keyring or credential files.
8. Be defensive: skip a conversation whose db cannot be opened; tolerate absent transcripts; never mutate anything; stay tolerant of a missing `brain/`.
9. Not in scope for v0.1: resume/delete/compact, writing MCP config, decoding `implicit/*.pb`.

## Message definitions, from the program itself (2026-12-30)

`agy` is a Go program that carries the protobuf descriptors it was built from (372 files, 6344 messages), so the names below are Antigravity's own and no longer guesses. They were read from `agy` 1.6.1; the two conversations on this machine were written by 2.39.0 and 1.5.30.

**The database is one `Trajectory`, split into tables.** `gemini_coder.Trajectory` has `trajectory_id` (1), `steps` (2), `generator_metadata` (3), `trajectory_type` (4), `parent_references` (5), `cascade_id` (6), `metadata` (7), `source` (8), `executor_metadatas` (9), `battle_mode_infos` (10). A `steps.step_payload` blob is a whole `gemini_coder.Step`: `type` (1), `status` (4), `metadata` (5), `subtrajectory` (6), and one of the step's own messages, such as `user_input` (19), `planner_response` (20), `error_message` (24), `shell_exec` (127), `generic` (140).

| Enum | Values that matter |
|---|---|
| `CortexStepType` | 14 `USER_INPUT`, 15 `PLANNER_RESPONSE`, 17 `ERROR_MESSAGE`, 132 `GENERIC`, 23 `CHECKPOINT` (compaction), 101 `SYSTEM_MESSAGE`, 90 `EPHEMERAL_MESSAGE`, 98 `CONVERSATION_HISTORY`, 127 `INVOKE_SUBAGENT`, 138 `ASK_QUESTION`, 8 `VIEW_FILE`, 9 `LIST_DIRECTORY`, 21 `RUN_COMMAND`, 5 `CODE_ACTION`, 38 `MCP_TOOL`, over 130 in all |
| `CortexStepStatus` | 3 `DONE`, 2 `RUNNING`, 9 `WAITING`, 6 `CANCELED`, 7 `ERROR`, 12 `INTERRUPTED` |
| `CortexTrajectorySource` | 1 `CASCADE_CLIENT` (the desktop app), 17 `CLI`, 16 `SUBAGENT`, 15 `SDK` |
| `CortexTrajectoryType` | 4 `CASCADE` (both samples), 17 `INTERACTIVE_CASCADE`, 6 `CHECKPOINT`, 22 `SIDE_QUESTION` |

- `CortexTrajectoryMetadata` (`trajectory_metadata_blob`): `workspaces[].workspace_folder_absolute_uri` (1.1), `created_at` (2), `parent_conversation_id` (5), `root_conversation_id` (6), `workspace_uris` (7), `nesting_depth` (17), `project_id` (18).
- `ConversationAnnotations` (`annotations/<id>.pbtxt`): `title` (1), `tags` (3), `archived` (4), `starred` (6), `last_user_view_time` (7), `pinned` (12).
- `CascadeTrajectorySummary` (`raw_summary`): also `source` (20), `trajectory_type` (22), `fork_parent_conversation_id` (24), `killed` (23).
- **Sub-agents** are conversations of their own, with `parent_conversation_id` set and `source` 16.
- **A compaction** is a `CHECKPOINT` step carrying `session_summary` and the step range it covers; the steps stay.

**MCP servers, as `agy` 1.6.1 writes them** (seen with `agy mcp add` in an empty home without a network): `{"mcpServers": {name: ...}}` in `~/.gemini/config/mcp_config.json`. A local server has `command`, `args`, `env`; a remote one `serverUrl` and `headers`; either may carry `disabled`. The kinds are `stdio` and `http`: `sse` is refused.

**The account name** is `agy.onboarding.lastLoginUsername` in the desktop app's `app_storage.json`, a plain string with the address that signed in last. Tether.ai reads that one key, for both agents, because they share the login (decided on 2026-12-30; before that the file was not opened). A machine that only ever ran `agy` has no such file, and its account has no name. The keyring, the cookies and web storage, and the logs are not opened.

**The transcript pairs results with calls by order.** A tool result (`source: MODEL`, any type that is not `PLANNER_RESPONSE`) answers the oldest call of the planner response before it that has no result yet; 59 calls and 59 results in the 92-step conversation. Error messages can come in between. A step type's transcript name is its enum name without the prefix.

## What Tether.ai changes, and what `agy` then lists (2026-12-30)

The delete and rename below were tried with `agy` 1.6.1 in a container without a network or a sign-in, on copies of the fixtures.

- **Delete** removes `conversations/<id>.db` with its `-wal`, `brain/<id>/`, `annotations/<id>.pbtxt` and `presence/<id>.lock`, and the same for its sub-agents. **Rename** sets `title` in `annotations/<id>.pbtxt`. Neither writes the summaries database.
- `agy conversations list` does not start the engine. It leaves out a conversation whose file is gone at once, and shows a new name only later: it reads the title from the summaries database.
- When the engine starts it reconciles the summaries with the conversation files (`[Summaries] reconcile checked 2 conversations, restored 2`). After that the list shows the names from the annotations, one with non-ASCII letters included, and not the deleted conversation. So a change shows in `agy` after its next start.
- Whether the desktop app does the same after a restart has not been tried (24.2.6).
- **MCP servers:** `agy mcp list` reads a `mcp_config.json` Tether.ai wrote, with a stdio server, an http one (`serverUrl`, `headers`) and a switched-off one (`disabled`).

### The write spike (24.2.1): go, for both programs

Run on 2026-12-30 with a signed-in account: `agy` 1.6.6 with a `--gemini_dir` of its own, and the desktop app 2.39.0 with a throwaway home. The real conversations were not touched.

| Question | `agy` 1.6.6 | Desktop 2.39.0 |
|---|---|---|
| A conversation copied under a new id is listed, opened and continued | yes | not tried apart from the next row |
| One built from nothing, or from another agent's session | yes | yes, listed under its folder's project (one that exists; see Project linkage) |
| The answer uses what was said before | yes, also for an edited reply, a shortened output and a removed turn | yes |
| Written while the program is open | the next start reads it | listed only after a restart |

**What a written conversation needs.** The database with its seven tables (`PRAGMA user_version` 1, page size 32768), one `trajectory_meta` row (type 4, source 1 for the desktop app and 17 for `agy`), the `main` row of `trajectory_metadata_blob`, and the steps. `gen_metadata`, `executor_metadata` and the summaries can be left out. The program makes its other files when it opens the conversation. A transcript written beforehand is kept and added to.

| Step | Header (`metadata`: 1 created, 3 source, 8 done, 20 place) | Content |
|---|---|---|
| Prompt, 14 | source 4 | 19: text in 2 and in 3.1 |
| Reply, 15 | source 2 | 20: text in 1 and 8, thinking in 3, calls in 7 (1 id, 2 name, 3 arguments as JSON), 12 is 2 |
| Tool result, 132 | source 2, the call in 4 (1 id, 2 name, 3 arguments) | 140: arguments in 1 (name, value), output in 2.1 |
| System message, 101 | source 5 | 114: text in 1, title in 2.1, text again in 2.10.1 |

Field 20 of the header is the step's place: the trajectory id (1), its number (2, left out for 0) and the conversation id (4). The content holds a copy of the header in field 5.

- **A system message (101) is read by the model and not shown on the screen.** Notes of another agent travel this way.
- A call keeps a tool name Antigravity does not have (`Bash`), and the model goes on from it.
- **Locked thoughts** (20.14, and field 7 of a call) can be left out. Nobody can read what is in them, so Tether.ai drops them from an edited reply and from a copy with something removed. In a trial that kept a reply's thoughts, the model still mentioned the word that had been edited out of the reply.
- **Two copies of the words.** The program and the model use the database; the transcript is only written to. An edit changes both, and the parts under `logs/chunks/`.
- **A compacted conversation** (a `CHECKPOINT` step, 23) names the steps its summary covers and repeats what was in them. Tether.ai copies it whole or with shorter outputs, and removes no message from it.

Not tried: pictures (they arrive as a note), a real compaction, very long conversations.

## Unverified (TBV) and open questions

1. **Account switching and multi-account**: `AGY_ACCOUNT` implies multiple signed-in accounts, but where accounts are stored (keyring item names, file fallback path) and what a switch changes was not observed. Only one account was involved.
2. **Does the transcript always exist and stay in sync?** Both samples have it. A conversation without one is listed, and its messages say they are not supported yet, so this blocks nothing.
3. **Desktop and CLI cross-resume**: the CLI lists desktop conversations, but resume across the two apps is unverified. Reading takes each conversation from the app that owns it (`app_data_dir`).
4. **Step protobuf**: the field names are known (above), and only 4 step types have been seen in a real conversation. The reader takes messages from the transcript, so an unseen type is shown as a tool result.
5. **Artifacts**: no plan, walkthrough or screenshot has been seen. They are files under `brain/<id>/` and are not read as messages.
6. **Compaction backups and desktop-side deletion** behaviour is unknown; `implicit/*.pb` (likely encrypted) is never read.
7. Sample size is two conversations on one machine, one OS, one model; a migrated-from-IDE install (with `antigravity-ide`, `.pb` conversations or VS Code `state.vscdb`) may differ.
