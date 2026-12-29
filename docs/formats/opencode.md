# OpenCode: sessions, accounts and CLI/desktop relation

## Summary

- OpenCode v2.5.1 keeps everything in one SQLite file, `~/.local/share/opencode/opencode.db` (WAL mode). There are no per-session JSON files.
- Sessions live in `session_v2`. Messages are in `session_message`, ordered by `seq`. Message content is a JSON blob in `data`.
- Tool calls, reasoning and text are the parts of an assistant message. OpenCode 2.5.1 keeps them as rows of `session_part` and leaves `data.content` empty; older versions, and `session import`, keep them inside `data.content[]`. Read both.
- Ids are `ses_` / `msg_` plus a 26-character suffix. Projects are 40-hex ids (the git root commit for git repos). Times are epoch milliseconds.
- Accounts: the `credential` table (integration_id, label, value, active) is the multi-account store. `opencode auth list|login|logout|switch|export|import` manages it. Legacy `account` and `control_account` tables are empty. Never read `value`.
- CLI and desktop share one background HTTP service (`opencode serve --service`, loopback, password in `service.json`) and therefore one database. The desktop bundles a byte-identical copy of the CLI binary.
- Sessions started in either front end appear in both because both talk to the same service and database.
- Multi-profile is only possible by overriding `XDG_DATA_HOME` / `XDG_CONFIG_HOME` / `XDG_STATE_HOME`, or `OPENCODE_DB`. This is TBV for the desktop.
- The schema has 75 migrations. Gate the adapter on the latest `migration.id`, the table set, and `session_v2.version`.
- Reading a copy of the db plus its -wal is safe. Reading the live file read-only is normally safe under WAL, but the report only verified the copy approach.

## What was checked on 29 December 2026

Real OpenCode 2.5.1 sessions were made in a container without a network and with an empty home, against a small scripted model on the loopback address. No login, quota or file of a person was used. The sessions cover: text, reasoning, `read`, `glob`, `edit`, `write` and `shell` calls, a failed call, an image, a sub-agent, a fork, a compaction (completed and failed), a model switch, an archived session, a session in a sub-folder and in a folder without git, a local MCP server and skills. What they showed is marked **Checked** below and replaces what was guessed before.

## Environment inspected

| Item | Value | Evidence |
|---|---|---|
| OS | Linux, user home `~` | `uname` |
| CLI | `opencode v2.5.1`, `~/.opencode/bin/opencode` (274,344,112 bytes, mtime 1985 so reproducible build) | `opencode --version` |
| Wrapper | `~/.opencode/bin/opencode2`, a 47-byte sh script that `exec`s `opencode` | `cat` |
| Desktop | deb `opencode 2.5.1` in `/opt/OpenCode` (Electron; app id `ai.opencode.desktop`) | `dpkg -l`, `ls` |
| Bundled CLI | `/opt/OpenCode/resources/opencode-cli`, identical to `~/.opencode/bin/opencode` | `cmp` reported identical; `opencode-cli.version` = `2.5.1` |
| Desktop staged CLI | `~/.config/ai.opencode.desktop/cli/2.5.1-x64/opencode-cli` (same size) | `ls` |
| Running process | one `opencode serve --service` (pid in `service.json`), listening on 127.0.0.1 | `ps`, `ss -ltnp` |
| Data counts | 4 sessions, 708 messages, 3 projects, 75 migrations, 2 credential rows | Python `sqlite3` on a copy |

Method: the db and its -wal and -shm were copied to the scratchpad and queried read-only. The `sqlite3` CLI is not installed, so Python's `sqlite3` module was used. Only schema, counts and JSON key shapes were read. Secret columns were never selected. Only `--help` text of the CLI was run, plus `opencode debug paths` (prints paths only).

`opencode debug paths` output (home shortened):

```
data   ~/.local/share/opencode     cache ~/.cache/opencode
config ~/.config/opencode          state ~/.local/state/opencode
tmp    /tmp/opencode               bin   ~/.cache/opencode/bin
log    ~/.local/share/opencode/log db    ~/.local/share/opencode/opencode.db
```

## Data map

| Path | What | Durable or cache | Read while running? |
|---|---|---|---|
| `~/.local/share/opencode/opencode.db` (28 MB) + `-wal` (15 MB) + `-shm` | Main SQLite db: sessions, messages, projects, credentials, automations, kv | Durable | Yes. Written only by the safe-write engine, row by row |
| `~/.local/share/opencode/log/opencode.log` (1.5 MB) | Structured text log, `timestamp= level= run= message= role=cli\|server` lines. Records "cli starting version=", "database schema bootstrap ... migrations=N", update checks | Cache or log | Yes. Can contain private paths and content, so do not index. |
| `~/.local/share/opencode/snapshot/<projectId>/<hash>/` | Shadow bare git repo used for step snapshots and revert (the `git --git-dir ... --work-tree <project>` calls in the log). Assistant messages carry `snapshot.start/end/files` | Durable-ish (revert data) | Yes (git objects) |
| `~/.local/share/opencode/shell/<projectId>/` | Per-project shell job files, empty or small here | Cache | Yes |
| `~/.local/share/opencode/tool-output/` | Spill-over for large tool output (empty here) | Cache | Yes |
| `~/.local/share/opencode/repos/` | Cloned repos for repo features (empty) | Cache | Yes |
| `~/.config/opencode/service.json` (64 B) | Config-side service secret. Keys: `password` only. SECRET, do not read | Durable (secret) | Do not read |
| `~/.config/opencode/` (no opencode.json here) | Global config dir. Only service.json exists on this machine | Durable | Yes |
| `~/.local/state/opencode/service.json` | Live service registration. Keys: `id`, `version`, `url` (http://127.0.0.1:PORT), `pid`, `password`. The password is a SECRET, read only the other keys | Runtime state | Read non-secret keys only |
| `~/.local/state/opencode/model.json` | UI model picks. Keys: `recent[]`, `favorite[]`, `variant{}` | Durable pref | Yes |
| `~/.local/state/opencode/prompt-history.jsonl` (43 lines) | TUI prompt history. Keys: `agents, files, mode, pasted, skills, text`. Private content | Durable | Yes, but private |
| `~/.local/state/opencode/frecency.jsonl` | Directory frecency. Keys: `frequency, lastOpen, path` | Cache | Yes |
| `~/.local/state/opencode/latest/{tui,locks}` | TUI state: `highlights.json`, `tabs.json`; locks dir empty | Cache | Yes |
| `~/.local/state/opencode/locks/` | Lock dir (empty at inspection) | Runtime | n/a |
| `~/.cache/opencode/bin/rg` | Downloaded ripgrep | Cache | Yes |
| `~/.opencode/bin/opencode`, `opencode2` | Installed CLI (curl installer layout) | Durable (binary) | n/a |
| `~/.config/ai.opencode.desktop/` | Electron userData for the desktop app. Contains `opencode.settings` (keys: `backgroundColor, backgroundNoticeShown, firstLaunchOnboardingComplete, windowIds`), `drafts.sqlite`, `cli/<ver>-x64/opencode-cli`, `logs/<ts>/main.log`, window-state json, `.updaterId`, Chromium caches | Mixed | Settings, logs, drafts yes. `Cookies`, `Local Storage`, `Session Storage`, `Partitions`: never read |
| `~/.config/ai.opencode.desktop/drafts.sqlite` | UI drafts/state: tables `document`, `state(name,key,value,updated_at)`, `blob`, `plugin`, `migration`, view `extension`. Holds prompt drafts (e.g. a `session:ses_xxxx:prompt` key) | Durable UI state | Private, skip |
| `/opt/OpenCode/` | Deb install: Electron runtime, `resources/app.asar`, `opencode-cli`, `app-update.yml` (generic provider, `https://opencode.ai/update/api/latest/desktop/opencode/`, channel `latest`) | Install | n/a |
| `/tmp/opencode` | Declared tmp dir | Cache | n/a |

Note: there is no `~/.config/OpenCode` and no `~/.local/share/opencode/storage/` directory. The old v1 JSON-per-message layout is absent here.

## Sessions

### Storage

- Engine: SQLite, one file, WAL journal mode (a -wal and -shm exist beside it). Table definitions are Drizzle-style (backticked names).
- Migration table: `migration(id TEXT PK, time_completed INTEGER)`, 75 rows. Ids look like `20261209143635_add_env_secret` (timestamp plus slug). Latest on this machine: `20261209143635_add_env_secret`. The log line at first start said "migrations=55" (CLI 2.2.1), so migrations are applied on service start by newer binaries.
- No FTS tables. No separate `message`/`part` v1 tables. Legacy migrations (`reset_v2_session_state`, `clear_v1_session_permission`, `import_legacy_credentials`) imply a v1 to v2 switch. Whether old v1 sessions were converted is TBV (none exist here).
- Event sourcing: `event_sequence(aggregate_id, seq, owner_id)` tracks the next seq per session (and per project). `event` is empty (0 rows), so events are not retained. Do not rely on it.

### Tables relevant to sessions

| Table | Rows | Purpose |
|---|---|---|
| `project` | 3 | `id` (40 hex), `worktree` (path), `vcs` ('git' or NULL), `name`, `icon_*`, `time_created/updated/initialized/active/archived`, `sandboxes` (JSON array text), `commands` |
| `project_directory` | 0 | extra dirs per project (`project_id, directory, type, strategy`) |
| `worktree` | 1 | `project_id, directory, strategy, time_created` |
| `session_v2` | 4 | the session row (columns below) |
| `session_message` | 708 | one row per message (`id, session_id, type, seq, time_created, time_updated, data JSON`) |
| `session_part` | 3 | optional per-part rows `(message_id, ordinal)` PK, `type, call_id, data JSON` |
| `session_inbox` | 0 | queued user input |
| `instruction_state` / `instruction_entry` / `instruction_blob` | 4 / 0 / 18 | per-session system instruction epochs (`initial_values`, `current_values` JSON, hash blobs) |
| `job` | 0 | background jobs (`session_id`, `child_session_id`, `kind`, `status`) |
| `automation` | 0 | scheduled actions |
| `artifact` | 0 | published artifacts |
| `blob`, `blob_ref`, `blob_v2` | 0 | attachment blobs (image/file data) |
| `codemode_repl_*` | 0 | codemode REPL state |
| `permission` | 1 | per-project permission grant (`project_id, action, resource`) |
| `kv` | 2 | cache of the models.dev catalog (`models-dev:v7:catalog`, ~800 KB) |
| `space`, `machine`, `workspace`, `env_secret` | 1/0/0/0 | misc. `env_secret.value` is a SECRET column |

### `session_v2` columns

| Column | Type | Notes |
|---|---|---|
| `id` | text PK | `ses_` + 26 chars (30 total) |
| `project_id` | text FK to `project.id` (ON DELETE CASCADE) | |
| `workspace_id` | text null | remote/workspace binding, NULL here |
| `parent_id` | text null | the session that started this one as a sub-agent. **Checked:** the sub-agent is a whole session of its own, with `agent` set (`general`) and the call's description as its title |
| `fork_session_id`, `fork_boundary` | text null | Fork source. `fork_boundary` is JSON, `{"type":"before"\|"through","messageID":"msg_..."}`. **Checked:** see "Fork" below |
| `slug` | text NOT NULL | random two-word name, e.g. `calm-island` |
| `directory` | text NOT NULL | absolute cwd of the session (the primary project link for display) |
| `path` | text null | the session's folder below the project's `worktree`: empty at the root, `sub` in `<worktree>/sub` (**checked**) |
| `title` | text null | short title, can be NULL while generating |
| `version` | text NOT NULL | OpenCode version that created the session (`2.2.1`, `2.5.1` seen) |
| `share_url` | text null | set when shared. NULL here |
| `summary_additions/deletions/files`, `summary_diffs` | int/int/int/text | diff summary. `summary_diffs` was the JSON text `null` |
| `metadata`, `revert`, `permission` | text JSON null | `permission` is `[]` when set. `revert` is NULL here |
| `cost` | real | total, 0.0 for all here (free/quota-limited models) |
| `tokens_input/output/reasoning/cache_read/cache_write` | int | running totals |
| `agent` | text | e.g. `build` |
| `model` | text JSON | `{"id","providerID","variant"}` |
| `time_created`, `time_updated` | int ms | epoch milliseconds |
| `time_idle`, `time_viewed`, `time_busy`, `time_compacting`, `time_archived`, `time_suspended` | int ms null | state timestamps. `time_archived` non-NULL means archived |
| `idle_outcome` | text | observed: `succeeded`, `failed`, `interrupted` |
| `resume_attempts` | int | default 0 |

### Messages and parts

`session_message.type` values observed (count): `assistant` (576), `idle` (44), `user` (43), `synthetic` (29), `system` (7), `compaction` (5), `model-switched` (4). Order messages by `seq` (unique per session via `session_message_session_seq_idx`). `seq` is increasing but not contiguous (the event counter is shared with non-message events). The `time_created` index is a fallback. All rows had `time_created <= time_updated`.

JSON shapes of `data` (names and types only; `T` = ms epoch int):

```
user:      {text:str, time:{created:T}, agents:[], files:[{data,mention:{start,end,text},mime,name,source:{type,uri}}],
            metadata?:{agent, model:{modelID,providerID,variant}, attachments:[], comments:[], displayText}}
assistant: {agent, model:{id,providerID,variant}, finish:str, rawFinish:str|null,
            cost:num, tokens:{input,output,reasoning,cache:{read,write}},
            time:{created,completed,streamed}, snapshot:{start,end,files:[str]},
            content:[ Content ]}
  Content = {type:"text", text}
          | {type:"reasoning", text, time:{created,completed}, native:{reasoningField}}
          | {type:"tool", id, name, executed:bool, time:{created,ran,completed},
             state:{status, input:{...}, content:[{type:"text",text}], metadata:{truncated}, error?}}
idle:      {outcome:"succeeded|failed|interrupted", time:{created}, error?:{type,status,message,response:{body}}}
system:    {text, description, time, metadata:{instructionSources:[], notice, instructionDelta?}}
synthetic: {text, time, description?, metadata?:{source:"shell", state, exit, jobID, shellID, truncated}}
compaction:{status:"completed", reason:"auto", summary, cost, tokens{...}, model{...}, metadata:{keepID}, time}
model-switched: {model{...}, previous{...}, time}
```

Enums seen:

| Field | Values |
|---|---|
| assistant `finish` / `rawFinish` | `tool-calls`/`tool_calls`, `stop`/`stop`, `error`/null |
| tool `state.status` | `completed` (729), `error` (13) (`pending`/`running` possible, TBV) |
| content `type` | `text`, `reasoning`, `tool` |
| tool `name` | `edit`, `shell`, `read`, `grep`, `write`, `question`, `glob`, `websearch`, `skill`, `webfetch` |
| `idle.error.type` | `provider.quota` (status 402) |

**Parts (checked).** A session that 2.5.1 wrote has `"content":[]` in every assistant row, and one `session_part` row for each part: `ordinal` counts from 0 inside the message, `type` is `text`, `reasoning` or `tool`, `call_id` is the tool call's id, and `data` is the same object that `content[]` holds elsewhere. A session made by `session import`, or by an older version, has no part rows and its parts inline; OpenCode reads both, and goes on with an imported session in either form. Rule for a reader: when a message has part rows, they are its content, in the order of `ordinal`; otherwise its `data.content` is.

**Sub-agents (checked).** The call is a `subagent` tool with `{agent, description, prompt}`; its result's `metadata.sessionID` names the child session. The call returns at once. What the sub-agent answered arrives later as a `synthetic` message of the parent, `metadata:{source:"subagent", childID, agent, state}`, with the text between `<background-result ...>` tags. The child's first message is a `user` row that starts with "You are a subagent spawned by another session."

**Compaction (checked).** `{status:"completed", reason:"auto", model, summary, metadata:{keepID}, cost, tokens, time}`. `keepID` is the first message still sent as it is; the ones before it are replaced by the summary for the model and stay in the database. A failed one has `status:"failed"` and `error:{type,message}` and no summary, and the `idle` row after it says `outcome:"failed"`.

**MCP tools (checked).** A call to an MCP server is named `<server>_<tool>`, or goes through the `execute` tool as `tools.<server>.<tool>(input)`.

Tool call and result shape: one tool call is one element of `content[]` with `id` (call id), `name`, `state.input` (tool-specific JSON, e.g. `{path: ...}` for `read`), `state.content[]` (result as text blocks), `state.status`, `state.error` on failure, and `time.created/ran/completed`.

Token and cost: totals on `session_v2`, per-message on assistant and compaction `data.tokens` and `data.cost`.

Model and provider: `session_v2.model`, assistant `data.model`, `model-switched` messages record switches.

Ids: sessions `ses_*`, messages `msg_*` (30 chars), tool call ids opaque strings, project ids 40-hex, no `prt_` ids since parts have no id column.

### List sessions

```sql
SELECT s.id, s.slug, s.title, s.directory, s.project_id, p.worktree, p.vcs,
       s.parent_id, s.fork_session_id, s.version, s.agent, s.model,
       s.share_url, s.cost, s.tokens_input, s.tokens_output,
       s.time_created, s.time_updated, s.time_archived
FROM session_v2 s JOIN project p ON p.id = s.project_id
WHERE s.parent_id IS NULL            -- top level only (CLI `session list` does this)
ORDER BY s.time_updated DESC;
```

### Read one session in order

```sql
SELECT id, type, seq, time_created, data
FROM session_message WHERE session_id = :sid ORDER BY seq;
-- optional normalized parts:
SELECT message_id, ordinal, type, call_id, data
FROM session_part WHERE session_id = :sid ORDER BY message_id, ordinal;
```

Parse `data` as JSON and dispatch on `type`. Children: `SELECT id FROM session_v2 WHERE parent_id = :sid`.

### Project and worktree linkage

`session_v2.project_id` points to `project.id`. `project.worktree` is the root path, and `session_v2.directory` is the actual cwd (can be a sub-folder or `~` for a project with no VCS). `project.vcs` is `git` or NULL. For git projects the id equals the repository root commit hash. Snapshot (`snapshot/<projectId>/`) and shell (`shell/<projectId>/`) folders use the same id. A project may also have rows in `worktree` and `project_directory`. Non-git directories got an id too (2 of 3 projects here have `vcs` NULL).

### Deletion, archive, share, export

- Delete: `opencode session delete` removes a session and its children (per help). The schema cascades (`ON DELETE CASCADE` from messages, parts, instruction rows to `session_v2`). Archived sessions keep their rows and set `time_archived` (same for `project.time_archived`).
- Share: `share_url` column, NULL when unshared.
- Delete (**checked**): it leaves no row of the session in `session_v2`, `session_message`, `session_part`, `instruction_state` or `event_sequence`. `event_sequence` has no foreign key, so a delete has to name it.
- Export (**checked**): `opencode session export <id>` prints `{"info": Session, "messages": [...]}`. `info` has `id`, `projectID`, `parentID?`, `title`, `cost`, `tokens`, `outcome`, `time`, `location.directory`. Each message is its `data` with `id` and `type` added, and the parts of an assistant message are always inline in `content`.
- Import (**checked**): `opencode session import <file|url> [--directory]` keeps the session's id and every message's id, and refuses an id that is there ("Session already exists").
- Fork (**checked**): `opencode run --session <id> --fork` makes a new session with **new message ids** and the same `seq` numbers, `fork_session_id`, and `fork_boundary` naming the last message taken over, "through" it. The title gets ` (fork #1)`. A `synthetic` message with the text `<fork-notice>` and the description "Fork notice" follows the copied history.

### What an import writes

**Checked** by importing an exported session into an empty home and comparing every row with the original:

| Table | What is written |
|---|---|
| `project` | The row of the folder's project, if it is not there yet |
| `session_v2` | `id`, `project_id`, `directory`, `path`, `title`, `cost`, the token totals, `time_created`, `time_busy`, `time_idle`, `idle_outcome` and `version` as in the file; a new `slug`; `time_updated` is the time of the import |
| `session_message` | One row for each message, the same `id`, `type` and `time_created`; `seq` counts 1, 2, 3 without gaps; `time_updated` is the time of the import; the parts of assistant messages stay inline in `data.content` |
| `event_sequence` | `(session id, last seq, NULL)`: the next message takes its number from here |
| `worktree` | The folder of a git project, if it is not there yet, also for a repository without a commit |
| `session_part`, `instruction_state` | Nothing. OpenCode makes the instructions when the session goes on |

A repository with more than one first commit gets the lowest of their ids (**checked** with two). The token totals of a session also count the request that made its title, which is in no message.

`tests/adapters/opencode/imported.json` holds five sessions and the rows an import made of them. The rows Tether.ai writes are compared with these.

### Writing while OpenCode runs

**Checked** in the same container, with the background service running. A session was written as rows of `session_v2`, `session_message` and `event_sequence`, in one transaction, with a tool call and its result and a model of another provider. `opencode session list` showed it at once. `opencode run --session <id>` went on with it, and the model received the whole history, the tool call and its result included. A new title written into `session_v2.title` was shown by the next `session list`. A changed `text` in a `session_message` row was what the model received in the next turn. So the service reads the database for each request and keeps no copy of its own. What an open window of the TUI or of the desktop app shows until it is opened again was not checked: that needs a person (map task 22.3.7).

**The project's id may be wrong (checked).** A session was written for a git folder with commits, but with the id of a folder without git (`sha1("directory:" + path)`). OpenCode listed it, went on with it with its whole history, and moved it to a new project row with the id of the first commit. The first row stayed. So a writer that can't run git, as in Tether.ai's container, may use the folder's id.

**A message that only the model reads (checked).** A `synthetic` message without a `description` is sent to the model as a message of the user's role and is not shown in the conversation. One with a `description` is shown as a line with that text. A transfer uses the first kind for what the other agent's tools did.

**Result of the spike: go.** A written session is listed, opened and continued while the background service runs, so the adapter may declare `sessions.write` once its fault tests pass (ADR-18).

## Accounts

| Concept | Where | Notes |
|---|---|---|
| Provider credentials | table `credential(id, integration_id, label, value, connector_id, method_id, active, time_created, time_updated)` | 2 rows, 2 with integration_id, `active` set on 1. `value` is the SECRET. A provider (integration) can hold several credentials, and `active` marks the selected one, so multiple accounts per provider exist |
| Legacy cloud account | tables `account` (`email`, `url`, tokens, `token_expiry`), `account_state(active_account_id, active_org_id)`, `control_account(email,url,tokens,active)` | All empty here (0 rows). `email` is the only place a non-secret identity would appear, if populated |
| Env secrets | `env_secret(name, scope, scope_key, project_id, value)` | 0 rows. `value` is a SECRET |
| MCP OAuth | `opencode mcp auth` / `mcp logout` | Storage location not found (TBV, likely `credential` or a file) |
| Legacy auth file | migration `import_legacy_credentials` moved the old `auth.json` into `credential` | No `auth.json` found under `~/.local/share/opencode` here |

CLI help (`opencode auth --help`): subcommands `list` (integrations and credentials, `--format default|json`), `login` (connect an integration), `logout`, `export` ("print stored credentials, including secrets, as JSON", never run), `import`, `switch [target] [credential]` ("switch the active account for an integration"; credential by id or label).

Zen/console login: no dedicated subcommand and no org tables populated. `OPENCODE_API_KEY` appears in the binary strings. TBV whether Zen is just an integration in `credential`.

Safe identity for Tether.ai: `credential.integration_id`, `credential.label` (likely user-chosen, could be an email, treat as private), `credential.active`, and `account.email` when populated. Never read `value`, `access_token`, `refresh_token`.

Multi-profile: XDG env vars (`XDG_DATA_HOME`, `XDG_CONFIG_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME`) all appear in the binary. `OPENCODE_DB` (db path override) and `OPENCODE_CONFIG_DIR` also appear. `OPENCODE_DISABLE_CHANNEL_DB` also exists (channel-specific db names). Setting different XDG dirs gives an isolated profile with its own db, service.json and credentials. Evidence is from binary strings only, not tested, so TBV.

## CLI and desktop

- No column says which front end a session is from. A prompt does (**checked**): the desktop app writes `metadata.displayText` (with `attachments` and `comments`) into its `user` messages. The name occurs in the desktop app's code and nowhere in the CLI, and the prompts typed in the CLI have no `metadata`.
- The desktop is Electron (`app.asar` 255 MB, app id `ai.opencode.desktop`). It does not embed its own storage for sessions. `main.log` shows: "starting v2 background service", "v2 CLI executable resolved bundled /opt/OpenCode/resources/opencode-cli", "staged ... ~/.config/ai.opencode.desktop/cli/2.5.1-x64/opencode-cli", "v2 CLI background service ready".
- The service is `opencode serve --service` (CLI help: "Start the v2 API and web server", flags `--hostname --port --cors --service --stdio`). It listens on 127.0.0.1 and registers itself in `~/.local/state/opencode/service.json` (id, version, url, pid, password).
- In this snapshot the only service process was started at 16:13, before the desktop launched at 16:24, and its command is `~/.opencode/bin/opencode serve --service`. So the desktop attached to the CLI-started service rather than spawning its own. If the registered version differs, the log shows a restart (`background service starting reason=... previousVersion=...`).
- CLI commands default to the background service (`--standalone` runs a private server, `--server <url>` connects to another). Hence the TUI, `run`, `session`, `auth`, `mcp` and the desktop all read and write the one db through that service.
- Same ids and same db: yes (single db, single `session_v2` table). `--session <id>` / `--continue` resume sessions in the CLI, and desktop drafts reference `ses_*` ids. Cross-resume is consistent with the architecture but was not exercised (TBV).
- Shared: db, credentials, config (`~/.config/opencode`), MCP and plugins (the `opencode plugin` command writes global config).
- Desktop only: `~/.config/ai.opencode.desktop/` (window state, drafts.sqlite, Chromium data).
- `opencode pair` / `machine` add browser and remote access (one-time links, OpenTunnel). `--remote` exposes the server to the internet, do not run.
- Update: desktop uses electron-updater-style `app-update.yml` against `https://opencode.ai/update/api/latest/desktop/opencode/` but the install is a deb (`package-type` = `deb`). The CLI has `opencode upgrade [--method curl|npm|pnpm|bun|yarn|vp|brew|winget]` and logs "update check" / "OpenCode update available" often. `OPENCODE_DISABLE_AUTOUPDATE` exists.

## Config, MCP, agents and skills

The inspected machine had no `opencode.json`. The shapes of `mcp` and the skill folders were checked in the container; the rest is from help text and binary strings (TBV).

| Item | Path or mechanism |
|---|---|
| Global config | `~/.config/opencode/opencode.json` or `.jsonc` (names present in binary) |
| Project config | `opencode.json[c]` in the project (and parents). Disabled by `OPENCODE_DISABLE_PROJECT_CONFIG` / `OPENCODE_CONFIG_PROJECT_DISABLE` |
| Overrides | `OPENCODE_CONFIG` (file), `OPENCODE_CONFIG_DIR`, `OPENCODE_CONFIG_CONTENT`, `OPENCODE_CLI_CONFIG_CONTENT` |
| Show sources | `opencode debug config` ("List configuration sources"), `opencode debug agents` |
| MCP (**checked**) | `mcp.servers.<name>` in the config file: `{"type":"local","command":[program, args...],"environment":{...}}` or `{"type":"remote","url":...,"headers":{...}}`. `"disabled": true` switches one off; in this shape `enabled` is ignored. The older shape still works and has the servers directly under `mcp`: there `"enabled": false` switches one off. `opencode mcp add` writes the project's `opencode.json`, or the global one with `--global`. The values of `environment` and `headers` are secrets. A remote server is reached by streamable HTTP only: against an address that answers 405 it does not fall back to the older SSE (checked), so Tether.ai does not copy an `sse` server here. A server in both files of a folder is taken from `opencode.jsonc`, so a delete takes it from both |
| Agents, commands | Config dirs `agent(s)/`, `command(s)/` under the config dir or project `.opencode/` (TBV, not present) |
| Skills (**checked**) | Folders with a `SKILL.md`. Global: `~/.config/opencode/skills/` and `skill/`, `~/.claude/skills/`, `~/.agents/skills/`. Project: `.opencode/skills/` and `skill/`, `.claude/skills/`, `.agents/skills/`. A skill may be in a folder below these (`skills/nested/<name>/`). `~/.opencode/skills/` is not read. `OPENCODE_DISABLE_CLAUDE_CODE` and `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS` turn Claude's folders off (from the binary's strings). Front matter that is read (from its source): `name`, `description`, `metadata` (`opencode/autoinvoke`), `disable-model-invocation`; others are accepted and ignored |
| Plugins | `opencode plugin list|add|check|update|remove`. Adds to the global config |
| Instructions | `session` instruction rows list `instructionSources` (system message metadata) |
| Secrets | `service.json` (password), `credential.value`, `env_secret.value`, MCP header and env values in config |

## Concurrency and safety

- The db is WAL. A background service holds it open continuously, so a live `-wal` (15 MB at inspection) holds recent data. Copy the db, -wal and -shm together, or open the original with `?mode=ro` (or `immutable=0`) so readers see the WAL. Do not copy only the .db.
- Readers do not block the single writer in WAL mode. A checkpoint can run during reads. Never run `wal_checkpoint` or `VACUUM` from the adapter.
- Port or lock files: the service port is in `~/.local/state/opencode/service.json` (127.0.0.1, random port). `~/.local/state/opencode/locks/` and `latest/locks/` existed and were empty. No db lock file besides -shm.
- The API itself is reachable at that URL with a password. An adapter must not use it in v0.1 (the password is a secret).
- The log file is appended continuously. It contains private paths and content.
- Desktop `Cookies`, `Local Storage`, `Session Storage`, `Partitions` hold web state and must not be read.

## Version signals

| Signal | Where | Observed |
|---|---|---|
| App version | `opencode --version`, `service.json.version`, `/opt/OpenCode/resources/opencode-cli.version`, log `cli starting version=` | 2.5.1 (log also shows 2.2.1 earlier: 16 starts vs 28) |
| Schema version | `migration.id` (max id) and count | 75 rows, latest `20261209143635_add_env_secret` |
| Per-session version | `session_v2.version` | `2.2.1` (3 sessions), `2.5.1` (1) |
| Feature gates by migration | `session_part` (`20261029002625`), `blob*` (`20261025123711`, `20261130201611`), `session_v2.parent_time_updated_idx` (`20261203211648`), `session_v2.time_busy` (`20261029073502`), `project.time_archived` (`20261010180456`), `credential` (`20260611035744`), `project_directory` (`20260602182828`) | present |
| Message shapes | `session_message.type` and presence of `compaction`, `model-switched`, `system`, `synthetic` | as above |
| Update channel | `app-update.yml` channel `latest`, log `channel=latest` | |

## What an adapter should do

1. Find the data folder: `$XDG_DATA_HOME/opencode` or `~/.local/share/opencode`; `OPENCODE_DB` names another database.
2. Read the database as SDD 5.7 says: nothing is left behind, and only the tables on a list can be read. The list never has `env_secret` or `control_account`. Of `credential` only `id, integration_id, label, active` and its times can be selected, and of `account` only `id` and `email`.
3. Gate on the latest `migration.id` and on the tables and columns a write needs.
4. List the sessions without a `parent_id`. Stamp each by its own rows: `time_updated`, the last `seq`, the title and `time_archived`.
5. Read messages by `seq`, with their parts from `session_part`, or from `data.content` when there are none. `idle`, `model-switched`, `system` and unknown types are kept as they are and shown as no message.
6. Write what `session import` writes. A new session needs its project's row. The id of a project OpenCode has not seen (**checked**): the first commit of a git repository (`git rev-list --max-parents=0 HEAD`), and `sha1("directory:" + path)` for a folder without git or without a commit. A git project also gets a `worktree` row.
7. Delete by naming each table: those with a foreign key to `session_v2` (`session_part`, `session_message`, `instruction_state`, `instruction_entry`, `session_inbox`, `blob_ref` and two of `codemode_repl_*` in this version), then `event`, `event_sequence` and `session_v2` itself, for the session and its sub-agents. The database names the first group (`PRAGMA foreign_key_list`), so a table a later version adds is not forgotten.
8. Never read `service.json`'s password, the Electron `Cookies`, `Local Storage` and `Session Storage`, or `prompt-history.jsonl`.

## Still open

None of these stops reading or writing.

1. What `credential.label` holds, and what `active` covers, when a provider has several logins. No login was made in the container.
2. Whether an open TUI or desktop window shows an outside change before it is opened again (22.3.7).
3. Whether `XDG_DATA_HOME` and `OPENCODE_DB` give the desktop app a second profile. For the CLI, another `HOME` gives one (**checked**).
4. Whether sessions of the old v1 JSON storage are taken over on upgrade.
