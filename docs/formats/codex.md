# Codex (CLI and ChatGPT desktop): sessions, accounts and CLI/desktop relation

## Summary

- Both surfaces share one store: `~/.codex` (CODEX_HOME). The desktop app launches its own bundled `codex app-server` pointed at it.
- Source of truth for a session is a JSONL rollout: `sessions/YYYY/MM/DD/rollout-<ts>-<uuid>.jsonl`. Each line has `{ordinal, timestamp, type, payload, metadata?}`; line 1 is `session_meta`.
- SQLite indexes sit beside it: `state_5.sqlite` (`threads` table), `thread_history_1.sqlite` (projected turns/items), `turn_metadata_1.sqlite`, `logs_2.sqlite`, plus the desktop's `sqlite/codex.db` (thread catalog).
- `history.jsonl` is only a prompt-recall log (`session_id`, `ts`, `text`). `session_index.jsonl` maps id to thread name.
- Surface is identified by `session_meta.originator` and `source`: here `codex-tui` / `cli`. A desktop-created thread value is TBV (none exists on this machine).
- Account: `auth.json` (4.5 KB, mode 600). One login per CODEX_HOME. Its `tokens.id_token` is a JWT whose claims name the account: `email`, `name`, and `https://api.openai.com/auth` (`chatgpt_account_id`, `chatgpt_plan_type`, `organizations`). `tokens.account_id` is the same id as `chatgpt_account_id` and as `session_meta.creator_account_id`, which is also in `threads.creator_*`. Tether.ai opens the file for the account only and keeps the e-mail, name and id; the access and refresh tokens are never kept.
- Desktop (Electron, `~/.config/Codex`) holds a thread catalog in `~/.codex/sqlite/codex.db`, including ~100 ChatGPT cloud threads (host kind `chatgpt`) with no local rollout.
- Only 1 local session exists (1 CLI, 0 desktop). Findings about desktop-originated rollouts are TBV.
- The format moves fast (`state_5`, 64 migrations, per-record `ordinal`, "paginated" history mode): gate adapters on `cli_version` and schema.

## Environment inspected

| Item | Value |
|---|---|
| OS | Linux, user home `~` |
| CLI | `~/.local/bin/codex` = `codex-cli 0.177.4`; self-managed copy at `~/.codex/packages/standalone/releases/0.177.4-x86_64-unknown-linux-musl` (symlink `current`) |
| Desktop | deb `chatgpt` 26.1209.41427, installed in `/usr/lib/chatgpt` (Electron binary `ChatGPT`, `/usr/bin/chatgpt`); brand `chatgpt`, build flavor `prod` (`resources/linux-package-metadata.json`) |
| Bundled codex | `/usr/lib/chatgpt/resources/codex` (300 MB), reports `codex-cli 0.177.4` (same version as the standalone CLI), plus `codex-code-mode-host`, `cua_node/`, `rg`, `skills/`, `plugins/` |
| Electron data | `~/.config/Codex` (Chromium profile: `Default/`, `Local State`, `Cookies`, `IndexedDB`, `Local Storage`; not read) |
| Update | CLI: `codex update` and `~/.codex/version.json` (`latest_version`, `last_checked_at`, `dismissed_version`), standalone releases dir. Desktop: apt (`/etc/apt/sources.list.d/chatgpt.sources`) |
| Running at inspection | Desktop app was running with a child `resources/codex ... app-server` process, `node_repl`, `cua_node` server. No CLI session process seen. |
| Sessions found | 1 rollout, 1 `threads` row. 0 archived. |

All DBs were copied with -wal/-shm to a scratch folder and read with `mode=ro`. Note: tools used Python `sqlite3` (no `sqlite3` binary installed).

## Data map

All paths relative to `~/.codex` unless stated. Purpose is from names, schema and CLI help; content of most was not read.

| Path | What | Durable or cache | Read while running? |
|---|---|---|---|
| `sessions/YYYY/MM/DD/rollout-<ts>-<uuid>.jsonl` | Full session transcript (source of truth) | Durable | Yes (append-only, see Concurrency) |
| `sessions/…/rollout-<ts>-<uuid>.jsonl.zst` | The same transcript, compressed (see "Compressed rollouts") | Durable | Yes (replaced, never appended to) |
| `archived_sessions/` | Absent here; created by `codex archive` (TBV layout) | Durable | Yes |
| `history.jsonl` (mode 600) | Prompt history: `{session_id, ts, text}` | Durable | Yes |
| `session_index.jsonl` (+`.lock`) | `{id, thread_name, updated_at}` per named thread | Durable | Yes |
| `state_5.sqlite` (+wal/shm) | `threads` index, projects, sections, spawn edges, migrations | Durable index, rebuildable (has `backfill_state`) | Copy first |
| `thread_history_1.sqlite` | Projected turns and items with byte offsets into the rollout | Cache/projection | Copy first |
| `turn_metadata_1.sqlite` | Per-turn facts (blobs) | Cache | Copy first |
| `logs_2.sqlite` | App log rows (`logs` table, `thread_id`, `process_uuid`) | Cache/diagnostic | Copy first |
| `goals_1.sqlite`, `memories_1.sqlite`, `queue_1.sqlite` | Thread goals, memory stage outputs/jobs, queued messages (all empty here) | Durable features | Copy first |
| `sqlite/codex.db` | Desktop catalog: `local_thread_catalog`, automations, inbox, timeline ledger | Durable (desktop) | Copy first |
| `.codex-global-state.json`(+`.bak`, `.sqlite`) | Desktop UI/global state (key names only: `local-projects`, `electron-persisted-atom-state`, ...) | Durable (desktop) | Yes; may hold account-scoped keys, do not dump |
| `auth.json` (+`auth.json.lock`, `auth.lock`) | Login credentials. 4510 bytes, 0600, mtime 16:12 | Durable, secret | Read for the account (e-mail, name, id) only; tokens never kept |
| `config.toml` (0600) | User config (see below) | Durable | Yes |
| `installation_id` | 36-char UUID for this install | Durable | Yes |
| `version.json` | CLI update check | Cache | Yes |
| `models_cache.json` | Model catalog cache (~170 KB) | Cache | Yes |
| `external_agent_session_imports.json` | `{detected_connector_records, records}` import bookkeeping | Durable | Yes |
| `shell_snapshots/<thread>.<ns>.sh` | Per-thread shell environment snapshots (may contain env values: treat as secret) | Cache | Do not read |
| `thread-writer-locks/<thread>.lock`, `.coordination.lock` | Writer lock per thread | Transient | Existence only |
| `tui-thread-reference-capabilities/<thread>/` | CLI per-thread capability data | Cache | Skip |
| `skills/.system/*` | Bundled system skills (skill-creator, imagegen, openai-docs, ...) + `.codex-system-skills.marker` | Managed by app | Yes |
| `plugins/cache/{openai-bundled,openai-curated-remote}/<plugin>/<ver>`, `.tmp/plugins*`, `.tmp/bundled-marketplaces` | Plugin cache and marketplace clones | Cache | Yes |
| `cache/codex_apps_*` | Connector/app tool cache | Cache | Yes |
| `node_repl/events.jsonl`, `computer-use/config.json`, `pets/`, `visualizations/YYYY/MM/DD/<thread>/` | Bundled tool/runtime artifacts | Cache/artifacts | Yes |
| `packages/standalone/` | CLI self-update (`releases/`, `current`, `install.lock`) | Managed | n/a |
| `tmp/arg0-linux/`, `.tmp/*.lock`, `.sqlite-maintenance.lock`, `.sandbox_migration` | Runtime temp and locks | Transient | Skip |
| `~/.config/Codex/**` | Electron profile (cookies, local storage, IndexedDB, caches) | Mixed, contains secrets | Do not read |

Not present: `rules/`, `prompts/`, `AGENTS.md`, `log/`, `~/.agents`, any `~/.codex-*` alternate home.

## Sessions

### Rollout files

- Path: `sessions/YYYY/MM/DD/rollout-YYYY-MM-DDTHH-MM-SS-<uuid>.jsonl`; the date folder is the creation date (local time), the uuid is a UUIDv7 (`01a26ff6-...`) equal to `session_meta.id` and `threads.id`. TBV: `rollout_path` in the DB is absolute.
- One JSON object per line, UTF-8. Envelope: `{ordinal:int, timestamp:ISO8601, type:string, payload:object, metadata?:object}`. `ordinal` is a strictly increasing 0-based or 1-based line sequence (line 1 `session_meta`, then 1..36 here; TBV whether session_meta is ordinal 0). `metadata` appears only on `response_item` lines: `{client_authored, history_sequence, sampled_through_sequence, retained_source?, user_input_order?}`.

Record types observed in the one rollout (37 lines):

| `type` | `payload.type` | Count | Payload fields |
|---|---|---|---|
| `session_meta` | none | 1 (first line) | `id, session_id, timestamp, cwd, runtime_workspace_roots[], originator, cli_version, source, thread_source, model_provider, base_instructions{text,provenance}, history_mode, context_window{window_id}, account_scoped(bool), creator_user_id, creator_account_id` (git info absent here; `git` is null, TBV shape) |
| `event_msg` | `task_started` | 2 | `turn_id, root_turn_id, started_at, model_context_window, collaboration_mode_kind, turn_attribution` |
| `event_msg` | `thread_settings_applied` | 3 | `thread_id, thread_settings{model, model_provider_id, cwd, approval_policy, permission_profile, active_permission_profile, collaboration_mode, reasoning_summary, service_tier, runtime_workspace_roots, ...}` |
| `event_msg` | `item_completed` | 4 | `thread_id, turn_id, item, started_at_ms, completed_at_ms, content_token_count?`. `item.type` = `UserMessage{id, client_id, content[]}` or `AgentMessage{id, content[], phase}` (phase e.g. `final_answer`) |
| `event_msg` | `token_count` | 2 | `info{total_token_usage, last_token_usage, last_usage_includes_reasoning, model_context_window}`, `rate_limits{limit_id, limit_name, plan_type, primary, secondary, credits, ...}` |
| `event_msg` | `task_complete` | 2 | `turn_id, root_turn_id, started_at, completed_at, duration_ms, time_to_first_token_ms, last_agent_message` |
| `turn_context` | none (fields at payload root) | 2 | `turn_id, root_turn_id, cwd, model, approval_policy, approvals_reviewer, sandbox_policy, permission_profile, file_system_sandbox_policy, summary, disabled_plugin_ids, multi_agent_version, realtime_active, cyber_access_program, comp_hash` |
| `world_state` | none | 3 | `{full:bool, state{agents_md, skills, host_skills, tools, plugins_instructions, permissions, model, collaboration_mode, git_attribution, environments, ...}}`, a snapshot of injected context (may include AGENTS.md text: private) |
| `token_usage_record` | none | 2 | `model, response_id, session_id, thread_id, turn_id, root_turn_id, usage{...}, turn_token_usage, thread_token_usage` |
| `response_item` | `message` | 14 | `id, role (user/assistant/developer), content[{type: input_text/output_text, text}], internal_chat_message_metadata_passthrough`; assistant adds `phase, status` |
| `response_item` | `additional_tools` | 2 | `id, role, tools[]` (tool definitions) |

`token_usage` counters: `input_tokens, cached_input_tokens, cache_write_input_tokens, output_tokens, reasoning_output_tokens, total_tokens`.

Seen on 19 December 2026 in a Codex Desktop session (`cli_version` 0.178.0-alpha.5) that ran shell commands (task 10.1.2):

| `type` | `payload.type` | Fields |
|---|---|---|
| `response_item` | `custom_tool_call` | `id` (`ctc_...`), `status` (`completed`), `call_id` (`call_...`), `name`, `input` (a string), `encrypted_content`, `internal_chat_message_metadata_passthrough{turn_id, create_time}` |
| `response_item` | `custom_tool_call_output` | `id` (`ctco_...`), `call_id`, `output` (a list of `{type: "input_text", text}`), `internal_chat_message_metadata_passthrough` |
| `response_item` | `reasoning` | `id` (`rs_...`), `summary[]` (empty here), `encrypted_content`, `internal_chat_message_metadata_passthrough`. The reasoning text is only there encrypted |
| `event_msg` | `item_completed` | `thread_id, turn_id, item, started_at_ms, completed_at_ms`. `item.type` is `UserMessage`, `AgentMessage` (`phase`: `commentary` or `final_answer`), `Reasoning` (`summary_text[]`, `raw_content[]`) or `CommandExecution` (`id` `exec-...`, `process_id`, `command[]`, `cwd` as a `file://` URL, `parsed_cmd[]`, and the output) |

- **The shell is a code tool.** Every command is a `custom_tool_call` named `exec` whose `input` is a short JavaScript program: `const r = await tools.exec_command({cmd: "...", workdir: "...", max_output_tokens: N}); text(r.output);`. The command and the working folder are in the object literal, not in JSON. The output is `["Script completed\nWall time 0.2 seconds\nOutput:\n", "<what the command printed>"]` as two `input_text` parts. A call and its output share `call_id`, and the `CommandExecution` item of the same turn carries the same command in structured form.
- **Ids** (checked 26 December 2026): a tool call's `id` is `ctc_` and 50 hex characters, its output's is `ctco_` and a UUID, and a `CommandExecution` item's is `exec-` and a UUID (a hyphen, not an underscore). Hiding text in a shared session leaves them alone (`services/sharing.py`), because they link a call to its output.
- **No `function_call` or `local_shell_call` appeared** in this version, so those two stay TBV (older rollouts and other Codex builds may still write them).
- **`encrypted_content` is on calls and on reasoning.** It is opaque. Whether Codex needs it to resume a session whose calls were written by another program is not known (see Tier 16).
- **File edits** were made by the same `exec` tool (a heredoc or a Python script in the command), not by a separate `apply_patch` call.
- **Surfaces.** `originator` is `Codex Desktop` for the desktop app and `T3 Code` for T3 Code; both have `source: vscode`. The CLI wrote `codex-tui` with `source: cli`. Store `originator` as it is.
- **Archive.** `codex archive` moves the rollout to `~/.codex/archived_sessions/<same file name>` (one flat folder, no date folders), sets `threads.archived = 1` and `archived_at` (epoch seconds) and rewrites `threads.rollout_path`. The session keeps its `session_index.jsonl` line.
- **Still not seen:** `compacted`, `turn_aborted`, `error`, `web_search_call`. An adapter must tolerate unknown `type` and `payload.type` values.

Ordering within a turn (observed): `task_started` -> `additional_tools`/developer messages -> user message `response_item` -> `world_state` -> `turn_context` -> `thread_settings_applied` -> `item_completed(UserMessage)` -> assistant `response_item` -> `item_completed(AgentMessage)` -> `token_usage_record` -> `token_count` -> `task_complete`. Developer-role messages (permissions, environment, instructions) precede real user input; filter by `role=="user"` and `metadata.user_input_order` / `retained_source` to find the human prompt, or use `event_msg.item_completed` with `item.type=="UserMessage"` (cleaner).

### Session meta: surface and linkage

| Field | Example | Meaning |
|---|---|---|
| `originator` | `codex-tui` | Client that created the thread |
| `source` | `cli` | Source kind (`cli`; other values TBV) |
| `thread_source` | `user` | Who started it (`user`; sub-agents likely other, TBV) |
| `cwd` | `~/code/example` | Working directory, the project link |
| `runtime_workspace_roots` | `["~/code/example"]` | Workspace roots |
| `cli_version` | `0.177.4` | Writer version |
| `model_provider` | `openai` | Provider; model is in `turn_context.model` / `thread_settings.model` |
| `history_mode` | `paginated` | `legacy` (older, single-file) vs `paginated` (with `thread_history_1.sqlite` projection) |
| `base_instructions` | `{text, provenance}` | System prompt snapshot (large, private) |
| `creator_account_id` / `creator_user_id` | `2de12aab`, `user-sk...` | Non-secret account hint (shorten when displaying) |

### State database (`state_5.sqlite`)

Migration table `_sqlx_migrations` (max version 64, "thread listing indexes"). Tables: `threads`, `thread_dynamic_tools`, `backfill_state`, `thread_spawn_edges`, `remote_control_enrollments`, `external_agent_config_imports`, `thread_sections`, `rollout_migration_state`, `rollout_migration_skipped_rollouts`, `projects`, `project_roots`, `project_idempotency_keys`, `thread_attachments`, `guardian_review_feedback`, `thread_read_receipts`, `session_model_ids`.

`threads` columns: `id, rollout_path, created_at, updated_at, source, model_provider, cwd, title, sandbox_policy (JSON string), approval_mode, tokens_used, has_user_event, archived, archived_at, git_sha, git_branch, git_origin_url, cli_version, first_user_message, agent_nickname, agent_role, memory_mode, model, reasoning_effort, agent_path, created_at_ms, updated_at_ms, thread_source, preview, recency_at, recency_at_ms, history_mode, name, is_pinned, thread_section_id, section_position, section_entered_at_ms, project_id, originator, daybreak_enabled, creator_user_id, creator_account_id, attached_thread_parent_id`. Timestamps are epoch seconds (`*_ms` epoch ms). `backfill_state.status=complete` shows the table is built from rollouts at startup, so it is rebuildable.

Other DBs:

- `thread_history_1.sqlite` (migration max 10): `thread_turns(thread_id, turn_id, rollout_ordinal, status, started_at, completed_at, duration_ms, first_user_item_id, final_agent_item_id, rollout_byte_offset, rollout_end_ordinal, rollout_end_byte_offset, ...)`, `thread_items(thread_id, turn_id, item_id, rollout_ordinal, item_type, item_json, ...)` (item types seen: `userMessage`, `agentMessage`), `thread_history_projection_state`, `thread_realtime_items`. Lets a reader jump to a turn by byte offset.
- `sqlite/codex.db` (desktop): `local_thread_catalog(host_id, thread_id, display_title, source_created_at, source_updated_at, cwd, source_kind, source_detail, model_provider, git_branch, thread_source, project_id, conversation_origin, originator, ...)`, `local_thread_catalog_hosts(host_id, host_kind in local/ssh/wsl/remote-control/chatgpt)`, sync state, `automations`, `automation_runs`, `inbox_items`, `thread_timeline_ledger`, `active_chat_turns`. Migrations tracked in `codex_schema_migrations` (43 rows, latest `20261123142038_index_cached_unread_chats`, `app_version` 26.1209.41427). The app compares `local_thread_catalog` with the app-server's list only now and then (`last_full_reconciled_at` was 11 days old on 24 December 2026), so a session deleted elsewhere stays listed, even after a restart. The app itself removes one with `DELETE FROM local_thread_catalog WHERE host_id = ? AND thread_id = ?`; local sessions have the host id `local`.

### Counts and split by surface

| Source | Count |
|---|---|
| Rollout files | 1 |
| `threads` rows | 1 (`source=cli`, `originator=codex-tui`, `thread_source=user`, `archived=0`) |
| `local_thread_catalog`, host `local` | 1 (same thread, `source_kind=cli`) |
| `local_thread_catalog`, host kind `chatgpt` | 100 (cloud ChatGPT conversations, `source_kind=chatgpt`, no rollout locally) |
| Desktop-originated local rollouts | 0 |

### How to list sessions and read one in order

1. Preferred listing: open a copy of `state_5.sqlite` read-only (copy with -wal/-shm); `SELECT id, rollout_path, cwd, title, name, first_user_message, model, source, originator, cli_version, archived, created_at_ms, updated_at_ms, tokens_used, git_branch FROM threads ORDER BY recency_at_ms DESC`. Hide `archived=1` by default.
2. Fallback or cross-check: walk `sessions/*/*/*/rollout-*.jsonl`, parse the uuid from the filename (last 36 chars before `.jsonl`), read line 1 for `session_meta`. Also scan `archived_sessions/` (flat; confirmed 19 December 2026).
3. Names: `session_index.jsonl` (`id`, `thread_name`, `updated_at`) or `threads.name`; otherwise fall back to `title`/`first_user_message`.
4. Read one in order: stream the file line by line, `JSON.parse` each line, keep file order (equal to `ordinal`). Turn grouping: `event_msg.task_started.turn_id` ... `task_complete.turn_id`. Messages: `event_msg.item_completed` (`UserMessage`, `AgentMessage`) is the simplest; the raw model stream is `response_item.message`. Tokens: last `token_count.info.total_token_usage`. Model: `turn_context.model`. Skip or tolerate unknown types.
5. Tool calls: `response_item` `custom_tool_call` / `custom_tool_call_output` pairs, correlated by `call_id` (see above). The shell command is inside the JavaScript `input` of the `exec` tool.
6. Project linkage: `session_meta.cwd` / `threads.cwd`; `threads.git_*`; optionally `project_id` -> `projects` + `project_roots` (empty here); `config.toml` `[projects."<path>"]` trust.
7. Fork/sub-agents: `thread_spawn_edges(parent_thread_id, child_thread_id, status)`, `threads.attached_thread_parent_id`, `agent_nickname`, `agent_role`.

### Resume picker (CLI) vs desktop list

- `codex resume` shows a picker filtered by current cwd; `--all` removes the cwd filter; `--last` takes the most recent; also takes id or session name. `codex fork` and `codex agents` list similarly.
- Desktop list comes from `sqlite/codex.db` `local_thread_catalog` (local host built from the same threads, plus the `chatgpt` host for cloud chats), grouped by `thread_sections` / `projects`.

### Archive and deletion

- `codex archive <id|name>` and `codex unarchive` toggle `threads.archived`/`archived_at` and (TBV) move the rollout to `archived_sessions/`. `codex delete <id|name>` is a permanent delete ("Permanently delete"). Neither was run. An adapter must not do either in v0.1.
- `codex migrate-rollouts [--apply]` converts `legacy` to `paginated` history; dry-run by default. Do not run.

## Accounts

| Aspect | Finding |
|---|---|
| Credential file | `~/.codex/auth.json`, 4510 bytes, mode 0600, mtime 2026-12-13 16:12; plus `auth.json.lock` and `auth.lock` (0 bytes). Content not read. |
| Store setting | `cli_auth_credentials_store` is not set in `config.toml` (default behavior; file store is implied by the file's existence, keyring use TBV) |
| Multiple accounts | One `CODEX_HOME`. No `~/.codex-*` folders. `CODEX_HOME` env var is not set in the shell; bundled MCP config sets `CODEX_HOME=~/.codex`. Multi-account would need separate homes (TBV: documented override). |
| Non-secret hint | `session_meta.creator_account_id` (UUID), `creator_user_id` (`user-...`), `account_scoped` bool; same in `threads.creator_*`; desktop `codex.db` host id `chatgpt:<account_uuid>:<user_id>`; `.codex-global-state.json` keys suffixed with a hash. Do not decode ID tokens. |
| Plan info | `token_count.rate_limits.plan_type` in rollouts (value not recorded here) |
| CLI vs desktop login | Both point at the same `auth.json` (bundled `codex` runs with default home); the `app-server` also supports `--startup-sign-out`. Whether Electron keeps its own web session (Cookies in `~/.config/Codex`) is separate and secret. Evidence: the `chatgpt` catalog host account uuid matches `creator_account_id` prefix of the CLI session (same account). |

## CLI and desktop

| Question | Answer and evidence |
|---|---|
| Same store? | Yes. Desktop's `app-server` process is `/usr/lib/chatgpt/resources/codex ... app-server ... ~/.codex`; the config's `CODEX_HOME=~/.codex`. |
| Same binary version? | Bundled `codex` and `~/.local/bin/codex` are both 0.177.4. |
| Same rollout format/ids? | Yes, same `state_5` and sessions folder. The one CLI-created session appears in the desktop catalog (`host local`, `source_kind=cli`), so CLI sessions are visible in desktop. Desktop-created sessions in CLI: TBV (no sample; likely yes since the same `threads` table). |
| Originator values | Observed: `codex-tui` (CLI). Desktop value TBV (probably something like `Codex Desktop`; `.codex-global-state.json` has `local-work-originator-cutoff-at-ms`, suggesting a filter on originator). Adapter should store `originator` raw and map unknown to "other". |
| Desktop-only state | `~/.codex/sqlite/codex.db` (catalog, automations, inbox), `.codex-global-state.*`, `~/.config/Codex` Electron profile. Includes 100 cloud ChatGPT thread titles (private metadata, no transcript). |
| Shared config/MCP/skills | `~/.codex/config.toml` shared (desktop adds `plugins.*` and `mcp_servers.node_repl`); skills in `~/.codex/skills`; plugins in `~/.codex/plugins`. |
| Daemon | `codex app-server daemon`, `remote-control`, `--remote ws://...` exist; a CLI can attach to a running app server. |

## Config, MCP, skills and rules

`config.toml` (0600, 1.5 KB) structure, values here are paths/flags, no secrets seen; mask anything key-like:

```toml
[tui]                                   # screen_reader_detection_done = true
[marketplaces.openai-bundled]           # source_type, source
[plugins."browser@openai-bundled"]      # enabled = true  (also codex-app-tools, unified-computer-use, visualize)
[mcp_servers.node_repl]                 # command, args, env_vars[], startup_timeout_sec
[mcp_servers.node_repl.env]             # many env vars (mask all values)
```

- Expected sections (TBV, not present): `model`, `approval_policy`, `sandbox_mode`, `[profiles.*]`, `[projects."<path>"] trust_level`, `notify`, `cli_auth_credentials_store`.
- MCP management: `codex mcp` (do not run). Servers are `[mcp_servers.<name>]` with `command/args/env/url`.
- Plugin MCP: `plugins/cache/<marketplace>/<name>/<version>/.mcp.json`, for each `[plugins."<name>@<marketplace>"]` that is on. `codex mcp list` shows them under their plain names, with `enabled` as the file has it.
- Skills: `~/.codex/skills/<name>/SKILL.md` (system skills under `.system/`), bundled copies at `/usr/lib/chatgpt/resources/skills`. Repo `.agents/skills` and `~/.agents/skills` are TBV (neither exists). Plugins carry their own skills under `plugins/cache/<marketplace>/<plugin>/<version>/` in `skills/<name>/`; Codex calls them `<plugin>:<name>`. The system ones are loaded in every session.
- Rules/prompts/AGENTS.md: none present. `world_state.state.agents_md` shows AGENTS.md content is injected into sessions; discovery order is TBV.

## Concurrency and safety

- All SQLite files run in WAL mode with large live `-wal` (e.g. `state_5.sqlite-wal` ~1 MB vs 4 KB main file). The main file alone is stale: always copy db + wal + shm together, or open with `mode=ro` / `immutable=0` on a copy. Do not use `immutable=1` on live files.
- Locks: `thread-writer-locks/<thread>.lock` (per live thread), `.tmp/rollout-maintenance.lock`, `.sqlite-maintenance.lock`, `auth*.lock`, `session_index.jsonl.lock`. Existence of a thread lock suggests a live writer (TBV whether file is flock'd vs just present; this thread's lock remained after the CLI exited).
- Rollouts are append-only (one JSON per line), so a reader should ignore a trailing partial line and track `ordinal`/byte offset to tail. `thread_history_1.sqlite` stores `next_rollout_byte_offset` for the same purpose.
- Desktop app and its app-server were running during inspection; they own writes. Never write.
- Do not read: `shell_snapshots/`, Electron `Cookies`/`Local Storage`/`IndexedDB`, `world_state`/`base_instructions` payloads (may contain private instructions).

## Version signals

| Signal | Where | Observed |
|---|---|---|
| CLI version | `session_meta.cli_version`, `threads.cli_version`, `codex --version` | `0.177.4` |
| Desktop version | `codex.db.codex_schema_migrations.app_version`, `.deb` | `26.1209.41427` |
| State DB name/version | `state_5.sqlite`, `_sqlx_migrations` max | 5, 64 |
| Other DB generations | `thread_history_1` (10), `logs_2`, `goals_1`, `memories_1`, `queue_1`, `turn_metadata_1` | filename numeric suffix = generation |
| History mode | `session_meta.history_mode`, `threads.history_mode` | `paginated` (vs `legacy`) |
| Record envelope | presence of `ordinal` and `metadata.history_sequence` | present (older rollouts likely lack them; TBV) |
| Schema probing | `PRAGMA table_info(threads)` | use column presence rather than version numbers |

## What an adapter should do (read-only v0.1)

1. Resolve home: `$CODEX_HOME` else `~/.codex`; also let the user add extra homes.
2. Open `auth.json` for the account only (e-mail, name, id); never keep a token. Never open `shell_snapshots` or Electron profile data. Without a usable login, show the short `creator_account_id` hint.
3. List: glob `sessions/**/rollout-*.jsonl` (and `archived_sessions/**`), read first line for `session_meta`; enrich from a copy of `state_5.sqlite` (`threads`) when readable and `PRAGMA table_info` has the needed columns; fall back gracefully to files alone.
4. Stream-parse rollouts; map `item_completed` Message items to user/assistant turns; tolerate unknown `type`s; tail by byte offset; ignore trailing partial lines.
5. Group by `cwd` / git info; show `originator` raw (`codex-tui` = CLI). Treat `source_kind=chatgpt` catalog rows as cloud metadata, not sessions.
6. Gate on `cli_version` and `history_mode`; warn on unknown `state_N`.
7. Do not call `codex archive/delete/migrate-rollouts/login`; do not write any file.

## Checked on 17 December (six sessions: three desktop, three CLI; read-only)

What the first inspection marked TBV, now seen in real rollouts (Codex CLI 0.178.0, rollouts written by 0.177.4 and 0.178.0-alpha.5):

| Question | Answer |
|---|---|
| Desktop `originator` / `source` | `Codex Desktop` and `codex_work_desktop`, both with `source: "vscode"`. The CLI writes `codex-tui` with `source: "cli"` (older) or `"vscode"` (0.177.4, started from a terminal inside the desktop app's sandbox). The adapter labels by `originator` and keeps unknown values as they are. |
| Same store | Yes: desktop and CLI sessions sit side by side under `sessions/`. |
| `ordinal` | Starts at 0 on `session_meta`. |
| Which `user` messages were typed | A `response_item` message with `role: "user"` and envelope `metadata.user_input_order` was typed. The others (`<environment_context>`, `# AGENTS.md instructions ...`) are Codex's own and have no `user_input_order`. The adapter keeps a message as typed when it has `user_input_order` or does not start with one of those wrappers, so a later version that drops the field does not hide the conversation. `developer` messages are always Codex's. |
| Reasoning | `response_item` `reasoning`: `content[{type: "reasoning_text", text}]`, `summary[]`, `encrypted_content`. `event_msg` `item_completed` carries the same as a `Reasoning` item (`summary_text`, `raw_content`). |
| Account | `creator_account_id` and `creator_user_id` in every `session_meta`; no name or email anywhere in the rollouts. |
| Other `session_meta` values | `thread_source` is `user`; `git` is an object inside a repository and null outside; `cwd` is the project folder. |
| Archive | None of the six is archived; `archived_sessions/` is still unverified. |

Record shapes the adapter reads but that **no rollout on this machine contains yet**, taken from Codex's own protocol crate (`codex-rs/protocol/src/models.rs`):

- `function_call`: `{name, namespace?, arguments (a JSON string), call_id}`; `function_call_output`: `{call_id, output}`, where `output` is a string or a list of content items.
- `custom_tool_call`: `{name, input (free text), call_id}` with `custom_tool_call_output`; `local_shell_call`: `{call_id, action{type: "exec", command[]}, status}`.
- `web_search_call` and `image_generation_call` have no `call_id` and no output item, so they stay in `passthrough`.
- `compacted`: `{message, replacement_history?, ...}`. The adapter shows `message` as a system message and keeps the earlier messages, which stay in the file.
- `thread_rolled_back` (`num_turns`) appears only in legacy rollouts; paginated threads revert another way. The adapter turns it into a branch.

These stay marked TBV until the maintainer's tool-call sessions (task 10.1.1) exist.

## Writing a session into Codex (checked 19 December 2026 with `codex-cli 0.179.0`)

Done for a transfer, an import and a package, in a scratch `CODEX_HOME` and through `codex app-server` over stdio (the
process the terminal and the desktop app both talk to; it needs no login to read history): `thread/resume`,
`thread/turns/list` with `itemsView: "full"` and `thread/list`.

| Question | Answer |
|---|---|
| A rollout of `session_meta` and `response_item` messages only | Resumes under its name and folder with **0 turns**, and `thread/list` does not list it (its preview is empty). The model still sees the messages, which is why a model recalling the first one proves nothing about the screen. |
| What makes the history show | With no `history_mode` in `session_meta` (a `legacy` rollout), the events `task_started{turn_id, root_turn_id, started_at}`, `user_message{message, images, local_images, text_elements}`, `agent_message{message, phase}` and `task_complete{turn_id, root_turn_id, last_agent_message}`. A 498-turn, 996-message session shows 498 turns and 996 items. |
| `item_completed` (`UserMessage`, `AgentMessage`) alone | Shows nothing in a legacy rollout: turns but no items, and no turns without `task_started`. It is what a `paginated` rollout uses. |
| `history_mode: "paginated"` written by hand | `thread/resume` fails with an error (the records had no `metadata.history_sequence` and no projection in `thread_history_1.sqlite`, which Codex builds itself on resume for its own rollouts; which one it objects to was not isolated). Tether writes the legacy form. |
| `threads` row | **Needed.** A plain `thread/list` finds a rollout that has no row (the database was a copy of a real one with `backfill_state` complete), adds the row itself and takes the name from `session_index.jsonl`. But `thread/list` has `useStateDbOnly` ("indexed metadata without scanning JSONL rollouts for repairs"), and the terminal and the desktop app ask with it: checked 20 December with `codex-cli 0.179.0`, a session written after Codex first indexed its folder is **not listed** until a row exists, and is listed as soon as one does. `codex resume <id>` makes the row, which is why resuming first made the session appear. Tether.ai writes the row itself (the same values Codex stores for such a rollout, see below), with `INSERT OR IGNORE`, so a row Codex made is kept; undo restores the database. Without a database, or with a `threads` table it cannot fill, it writes no row. |
| Rows made by Codex for such a session | `source: cli`, `originator: codex-tui`, `history_mode: legacy`, `title`, `first_user_message` and `preview` set from the first user message, `name` empty (the name is read from the index), `has_user_event: 0` as in every row on this machine. |
| A `threads` row with an empty `preview` | **Not listed** with `useStateDbOnly` (checked 26 December 2026 with `codex-cli 0.180.0`). It happens to a session in which nobody typed anything. Filling `preview` alone is enough to have it listed, so Tether.ai puts the session's title there; `first_user_message` stays empty and no user message is written. |
| An assistant `response_item` message with no `agent_message` event | The model reads it and the conversation does not show it (checked 20 December with `thread/turns/list`: only typed text and the replies that have an event are items). A transfer uses this for tool calls and what they printed, so the person sees a clean conversation. |
| A resume writes to the rollout | It appends a `thread_settings_applied` record without an `ordinal`, so a reader must not rely on one. |
| Not checked | The desktop app's own window (it was running on the real home, so it was not opened or restarted). Whether its catalog (`sqlite/codex.db`) shows the session is inferred: it lists the same threads, and an earlier lab transfer is in it. |

## Unverified (TBV) and open questions

1. Desktop-created sessions: `originator`/`source` values, and whether CLI lists them (no sample; the desktop was only just installed and has made no local thread).
2. Tool-call record shapes (`function_call`, `local_shell_call`, `custom_tool_call`, outputs, `compacted`, reasoning) are absent from the single short sample; `session_meta.git` shape when inside a repo; fork lineage fields.
3. `archived_sessions/` layout and archive/delete semantics (also whether `archive` moves the file); keyring vs file credential store and multi-account via `CODEX_HOME`; how `cli_auth_credentials_store` defaults in 0.177.4.
4. Whether `ordinal` starts at 0 on `session_meta`; legacy (pre-`ordinal`, pre-`paginated`) rollouts and how the 64 migrations changed shapes.

## Is Codex in use? (not yet checked against a running Codex)

Tether.ai looks for a process called `codex`, a pid in `app-server-daemon/daemon.pid`, and a change in the last 10
seconds to a rollout, `history.jsonl` or a `*.sqlite-wal` file. The pid file's shape (a bare number or JSON with a
`pid` field) and the process name are assumptions: no running Codex was inspected for them.

## Compressed rollouts (checked on 26 December 2026)

From Codex's source (`codex-rs/rollout/src/compression.rs`) and a run of Codex 0.180.0 on sample sessions:

- **What:** a rollout not modified for 7 days becomes `<name>.jsonl.zst` (zstd, level 3), in `sessions/` and in `archived_sessions/`. The modified time is kept and the plain file is removed.
- **When:** a background pass at start, at most every 6 hours, behind the feature `local_thread_store_compression`. It is off by default in the CLI; the desktop app can ask for a pass itself.
- **Reading:** Codex opens either file. When both are there (a pass that stopped halfway), the plain one counts. `threads.rollout_path` keeps the plain name.
- **Going on with a session:** Codex unpacks it to the plain file and removes the compressed one before it adds a line.
- **Deleting:** Codex removes both files.
- **Claude Code (2.1.358)** has no compressed form: its transcripts are always `.jsonl`.
