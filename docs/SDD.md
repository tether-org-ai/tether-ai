# SDD — Tether.ai (Cross-Agent Session, Skills & MCP Manager)

<img src="design/brand/logo/svg/tether-mark.svg" alt="Tether.ai logo" width="96">

Dec 8, 2026 · @mirage_14_48 · revised Dec 9, 2026 (session sharing, section 9.5; renamed from Switchboard to Tether.ai) · revised Dec 10, 2026 (single-admin authentication, section 11.2) · revised Dec 17, 2026 (GitHub Copilot app, section 5.8) · revised Dec 29, 2026 (v0.3 broken down, section 20.3)

This document describes how to build what Doc specifies. Requirement IDs (FR-, NFR-, AC-) refer to that SRS.

## 1. Overview

Tether.ai is one Python process: a FastAPI server, background workers and two SQLite files, with a React single-page app built into the package. Agent formats live only in adapters. Only the write engine changes agent files, and every change it makes can be undone.

### 1.1 Design goals

| Goal                    | How the design meets it                                                                                | SRS                          |
| ----------------------- | ------------------------------------------------------------------------------------------------------ | ---------------------------- |
| Never damage agent data | Adapters return write plans; one engine applies them with snapshot, atomic write, verify and journal   | C-2, FR-SAFE-\*              |
| Survive format changes  | Tested versions listed per adapter; unknown fields kept as passthrough; contract tests on real fixtures        | C-4, NFR-COMP-01, NFR-REL-01 |
| Easy to extend          | Adapters are entry-point plug-ins with a shared contract test suite                                    | NFR-MAINT-01                 |
| Fast on large histories | Incremental fingerprint scan, a process pool for the first index, SQLite FTS5, virtualised UI lists    | NFR-PERF-\*                  |
| Zero setup              | `uvx tether-hub` starts the server, finds agents and opens the browser                                 | NFR-USE-01                   |
| Safe on any network     | Single admin login (Argon2id), `HttpOnly` session cookie, rate-limited sign-in, Host and Origin checks | NFR-SEC-\*                   |

### 1.2 Design principles

1. **Dependencies point inward.** Interfaces (API, CLI) call services. Services call adapters, the index and the engine. Everything uses the domain models. Adapters never import services.
2. **Read freely, write through one door.** Any module may read agent files. Only `engine` writes them. The data folder `~/.tether/` is written by the index, the journal and the engine.
3. **Plan, then apply.** Every write is first a plan the user can inspect (`dry_run`), then an operation the engine runs.
4. **The index is a cache.** `index.db` can be deleted at any time and rebuilt. History that must survive lives in `history.db`.
5. **Fail closed.** If an adapter meets an agent version it was not tested on, or the live guard is unsure, the action is blocked, not attempted.
6. **UI and CLI parity.** Both call the same service layer, so every feature works in both.

## 2. Architecture

Tether.ai has five layers: clients, the API, services, three back-end components (adapters, write engine, index), and the disk. Requests flow downward only. The write engine is the single path by which anything changes in agent folders.

&#91;embedded content: Component architecture · clients, services, adapters, engine, index, disk\]

The web app reaches services through the API. The CLI calls the same services directly. Adapters and the index only read agent files; the write engine applies plans.

### 2.1 Component responsibilities

| Component    | Owns                                                                          | Does not                                        |
| ------------ | ----------------------------------------------------------------------------- | ----------------------------------------------- |
| Web app      | Screens, URL state, plan previews, live refresh                               | Hold business rules or talk to the disk         |
| CLI          | Commands, confirmation prompts, `--json` output                               | Use HTTP; it calls services in-process          |
| API          | Auth, request checks, routing, jobs, event stream, OpenAPI                    | Call adapters, the index or the engine directly |
| Services     | Use cases: list, search, view, plan writes, transfer, undo; capability checks | Parse native formats or write files             |
| Adapters     | Native formats: detect, read, convert, build plans, resume commands           | Write to disk                                   |
| Write engine | Guards, snapshots, atomic apply, verify, rollback, journal, retention         | Know any agent format                           |
| Index        | Scanning, watching, full-text search, the `index.db` cache                    | Hold state that cannot be rebuilt               |

### 2.2 Runtime model

- **One process.** Uvicorn runs the async FastAPI app on the main event loop. Blocking file and SQLite work runs in a thread pool through `anyio.to_thread`.
- **Job runner.** One write worker (writes are serialised) and four read workers, all threads.
- **Indexer.** A watcher thread, plus a process pool used only during a full scan.
- **Databases.** One SQLite connection per thread. `index.db` uses WAL with `synchronous=NORMAL`; `history.db` uses WAL with `synchronous=FULL`.
- **Global write lock.** `~/.tether/run/write.lock` (an OS file lock) is held for the whole of each apply, by the server or the CLI.

### 2.3 Example flow: send a session to Codex

1. The web app calls `POST /api/plans/transfer`.
2. `TransferService` asks the Claude Code adapter for the UIR, normalises it, and asks the Codex adapter for a plan.
3. The API returns the plan id; the web app shows the preview.
4. On "Apply", the job runner hands the plan to the write engine, which guards, snapshots, applies and verifies (section 8).
5. The watcher sees the new file; the index updates; an `index.changed` event refreshes the UI; the result dialog shows `codex resume <id>`.

## 3. Repository and package layout

One monorepo holds the Python package, the web app, the fixture kit and the docs. Python uses `uv` with a `src/` layout; the web app uses `pnpm`. The built web app is copied into the Python package, so the wheel is self-contained.

```text
tether-ai/
├── pyproject.toml              # hatchling build, entry points, deps
├── uv.lock
├── src/tether/
│   ├── __main__.py             # python -m tether
│   ├── domain/                 # pydantic models only, no I/O
│   │   ├── profiles.py  sessions.py  uir.py  skills.py  mcp.py
│   │   └── plans.py     operations.py  errors.py
│   ├── adapters/
│   │   ├── base.py             # AgentAdapter protocol, capabilities
│   │   ├── registry.py         # entry-point loading, version gating
│   │   ├── sdk/                # shared helpers: jsonl, paths, frontmatter, toml/json patch
│   │   ├── claude/  codex/                    # R1 read, R2 write
│   │   └── opencode/  cursor/  cursor_cli/  antigravity/  antigravity_cli/   # R3: read, then write
│   ├── index/                  # index.db schema, scanner, watcher, search
│   ├── engine/                 # executor, snapshots, journal, guards, recovery, gc
│   ├── services/               # sessions, transfer, handoff, sharing, skills, mcp, accounts, history
│   ├── transfer/               # normaliser, tool maps (yaml), path remap, package read/write, repo match
│   ├── api/                    # FastAPI app factory, routers, auth, jobs, SSE
│   ├── cli/                    # Typer app, one module per command group
│   ├── infra/                  # settings, paths, logging, sqlite helpers, fs utils
│   └── web/dist/               # built SPA (generated, git-ignored)
├── web/                        # React + Vite + TypeScript app
│   ├── src/{routes,features,components,api,lib}/
│   └── e2e/                    # Playwright tests
├── schemas/uir-1.0.json        # exported JSON Schema
├── tests/
│   ├── unit/  contract/  integration/  fault/  perf/
│   └── fixtures/<agent>/<version>/  # anonymised real data (fixture kit)
├── docker/Dockerfile  docker/compose.yaml
├── docs/                       # source of truth for all docs: user guide, adapter guide, ADRs, SRS, SDD
├── site/                       # the React website, written by hand (its own SDD is site/docs/SDD.md)
└── .github/workflows/          # ci, nightly, release
```

Import rules are enforced in CI with `import-linter`:

- `domain` imports nothing from the package.
- `adapters` may import `domain` and `adapters.sdk` only.
- `engine` and `index` may import `domain` and `infra`.
- `services` may import everything except `api` and `cli`.
- `api` and `cli` import `services` and `domain` only.

## 4. Domain model

All entities are Pydantic v2 models in `tether.domain`. They are immutable (`frozen=True`), serialise to JSON for the API, and hold no file handles or I/O.

### 4.1 Identity

- A **profile** is one agent identity on disk, such as `~/.claude`, `~/.claude-work` or one Claude Desktop account folder.
- A **session key** is stable across restarts: the first 16 hex characters of `sha256(agent + ":" + profile_id + ":" + native_id)`.
- A Claude Desktop session and the Claude Code transcript it points to are **one session** in the index. The Desktop pointer is stored as an extra source on the Claude Code session (ADR-10).

### 4.2 Core entities

```python
AgentId = Literal["claude", "codex", "opencode", "cursor", "cursor-cli",
                  "antigravity", "antigravity-cli", "copilot-cli", "copilot"] | str   # plug-ins may add ids
Surface = Literal["desktop", "cli", "vscode", "unknown"] | str   # where a session ran (FR-SES-18)

class AccountInfo(Model):
    account_uuid: str | None; org_uuid: str | None
    email: str | None; display_name: str | None

class Profile(Model):
    id: str                      # "claude:~/.claude-work"
    agent: AgentId
    kind: Literal["config-dir", "desktop-account"]
    root: Path
    account: AccountInfo | None

class SessionRef(Model):
    agent: AgentId; profile_id: str; native_id: str
    @property
    def key(self) -> str: ...

class SessionSource(Model):      # a file or db row that backs the session
    role: Literal["transcript", "pointer", "index-row", "tombstone"]
    path: Path; db_row: str | None = None

class SessionMeta(Model):
    ref: SessionRef
    title: str | None; cwd: Path | None
    created_at: datetime; updated_at: datetime
    message_count: int; size_bytes: int; models: list[str]
    sources: list[SessionSource]
    fingerprint: str             # hash of (path, size, mtime_ns) of every source

class Skill(Model):
    agent: AgentId; profile_id: str
    scope: Literal["global", "project"]; project: Path | None
    name: str; description: str | None
    path: Path; content_hash: str   # sha256 over sorted (relpath, bytes)
    frontmatter: dict[str, Any]

class McpServer(Model):
    name: str
    transport: Literal["stdio", "http", "sse"]
    command: str | None = None; args: list[str] = []
    env: dict[str, SecretStr] = {}
    url: str | None = None; headers: dict[str, SecretStr] = {}
    enabled: bool = True
    extra: dict[str, Any] = {}   # agent-specific keys, kept on round trip

class McpEntry(Model):           # a server as found in one agent
    agent: AgentId; profile_id: str
    scope: Literal["user", "project", "local"]; source: Path
    server: McpServer; spec_hash: str
```

### 4.3 Plans and operations

```python
class FileAction(Model):         # one atomic step for the engine
    kind: Literal["create", "replace", "delete", "mkdir", "symlink", "move",  # move, rmdir: R3
                  "rmdir", "copytree", "sqlite"]
    path: Path
    content: bytes | None = None            # create / replace
    expected_hash: str | None = None        # optimistic concurrency check
    target: Path | None = None              # symlink / copytree source, move destination
    sql: list[tuple[str, tuple]] | None = None   # sqlite statements

class WritePlan(Model):
    id: str; kind: str; title: str          # "transfer", "Send to Codex"
    actions: list[FileAction]
    guards: list[GuardSpec]                 # profiles/paths that must not be live
    verify: VerifySpec                      # adapter + ref to re-read after apply
    preview: list[PreviewItem]              # human diff per file
    warnings: list[str]
    expires_at: datetime                    # plans expire after 10 minutes

class Operation(Model):
    id: str; plan: WritePlan
    status: Literal["applying", "applied", "failed", "rolled_back", "undone"]
    snapshot_id: str | None
    started_at: datetime; finished_at: datetime | None
    result: dict[str, Any]; error: str | None
    undo_of: str | None = None
```

## 5. Adapter framework

Each agent is one adapter package, loaded from the `tether.adapters` entry-point group. Adapters read native data into domain models and turn domain models into write plans. They never write to disk themselves.

### 5.1 Contract

The protocol is the one in SRS section 9.2, with these rules:

- **Capabilities.** Each adapter declares a set from `sessions.read`, `sessions.write`, `sessions.import-native`, `skills.read`, `skills.write`, `mcp.read`, `mcp.write`, `accounts`. Services check capabilities before calling a method; the UI hides unsupported actions.
- **Pure reads.** `read_*` and `list_*` methods open files read-only, and SQLite databases with `mode=ro` URIs.
- **Plans only.** `plan_*` methods return a `WritePlan` and touch nothing.
- **Streaming.** `list_sessions` yields `SessionMeta` without parsing whole transcripts: it reads only the first and last records and counts lines.
- **Passthrough.** `read_session` keeps every native record it does not map in `UIRSession.passthrough`, so a same-agent write rebuilds the file byte for byte (NFR-REL-01).

### 5.2 Registry and versions

1. At start-up, `registry.load()` reads entry points, imports each adapter, and calls `detect()` to find profiles.
2. `installed_version()` runs the agent's `--version` with a 3-second timeout, or reads a version file. A result is cached for the process lifetime.
3. The version is shown (the app's footer, `tether doctor`) and never judged: a version above the adapter's newest `tested_versions` entry, older, or unreadable gives no warning and changes nothing (NFR-COMP-01, ADR-15).
4. An adapter that raises during load is disabled and reported. It never stops the app.

### 5.3 Adapter SDK

`tether.adapters.sdk` gives adapter authors shared, tested helpers:

- `jsonl`: streaming reader with byte offsets, and a writer that keeps line order. A `.zst` file reads as the lines it holds (`backports.zstd`, or the standard library from Python 3.14).
- `frontmatter`: parse and write `SKILL.md` YAML front matter.
- `jsonpatch_preserve`: change one key of a JSON file and keep the other keys, order and indentation.
- `tomlpatch`: the same for TOML, built on `tomlkit`, keeping comments.
- `livecheck`: process scan (`psutil`) by process name and working directory, plus file-age and lock-file checks.
- `contract`: the shared pytest suite every adapter must pass (section 17).

### 5.4 Claude adapter: the Claude Code source (R1)

Claude is **one agent** (`claude`) read from two sources: Claude Code transcripts (this section) and Claude Desktop pointers (5.5). They share one transcript store, so one adapter owns both, and each session gets a surface label from the records' `entrypoint` (`claude-desktop`, `cli`, `claude-vscode`). The rule for every agent: **one adapter per session store**. Codex and OpenCode are one adapter each covering CLI and desktop; Cursor and Cursor CLI, and Antigravity and Antigravity CLI, are separate adapters because their sessions live in separate places (see `docs/formats/README.md`).

| Concern    | Design                                                                                                                                                                        |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Profiles   | `~/.claude`, any `~/.claude-*` folder holding `projects/` or `settings.json`, the current `CLAUDE_CONFIG_DIR`, and paths from `config.toml`                                   |
| Sessions   | `<root>/projects/<encoded-cwd>/<uuid>.jsonl`. The real working directory is read from the records' `cwd` field, because the folder encoding loses characters                  |
| Records    | Typed `user`, `assistant`, `summary` and system records, linked by `uuid` and `parentUuid`. Unknown types go to passthrough                                                   |
| Write      | A new session gets a new UUID. Every record's `sessionId` is rewritten, and the file goes in the folder for the target working directory                                      |
| Skills     | `<root>/skills/*/SKILL.md` and project `.claude/skills/`                                                                                                                      |
| MCP        | User scope in the `mcpServers` key of `.claude.json` next to the profile; project scope in `.mcp.json`. Local scope per project inside `.claude.json` (to verify in spike M2) |
| Live check | For settings and MCP: a `claude` process with this config dir, or any transcript changed in the last 10 seconds. For one session: only that transcript changed in the last 10 seconds; a process naming the session is a warning |
| Resume     | `claude --resume <id>`, prefixed with `CLAUDE_CONFIG_DIR=<root>` when it is not the default                                                                                   |

### 5.5 Claude adapter: the Claude Desktop source (R1)

| Concern         | Design                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Profiles        | One profile per `<account>/<org>` folder under `claude-code-sessions/` in the Desktop data folder: `~/.config/Claude` on Linux, `~/Library/Application Support/Claude` on macOS. Its third-party inference mode keeps a second data folder beside it, `Claude-3p`, whose account folder is a profile named "Third-party inference" (`claude:desktop-3p/<account>/<org>`) |
| Sessions        | Each `local_<id>.json` pointer is read for title, working directory, model, times and the Claude Code session id it points to. The index joins it to the Claude Code session (ADR-10). `deleted_<id>` files are tombstones and hide that session. The transcripts in `priorCliSessionIds` are sources of the session with the role `earlier`, not sessions: they are not listed, and deleting the session deletes them, unless another session names them too. When the active transcript is gone, the newest earlier one stands for the session. |
| Accounts        | Email and name come from the pointer files' account fields where present (field names confirmed in spike M2)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Move to account | Plan kind `account-move` (FR-ACC-04): write the pointer into the target `<account>/<org>` folder, then remove it from the source folder; the transcript is untouched. Both steps are in one plan, so undo restores the pointer where it was                                                                                                                                                                                                                                                                                                                                                         |
| Copy to account | Plan kind `account-copy` (FR-ACC-07): (1) copy the transcript, and the transcripts listed in `priorCliSessionIds`, to new session ids, rewriting `sessionId` in every record; (2) write a new pointer in the target folder with a new `local_` id, the new `cliSessionId`, and the account-specific fields reset (`remoteMcpServersConfig`, `connectorKeyHolders`, `publishedArtifacts`, `prs`; the exact list is confirmed in spike M2). The source session is not changed, so the two copies never write the same file. A warning is shown when the two folders belong to different organizations (organization rules, and that the earlier thinking cannot be reused there; a move shows the same) |
| Surface         | FR-SES-18. Each Claude Code record carries `entrypoint` (`claude-desktop`, `cli`, `claude-vscode`). The first value is "started in"; every later change adds a "continued in" entry. A session is "listed in Desktop" for each account folder whose pointer opens the transcript. A fork gets a new pointer in each of those folders |
| MCP             | `claude_desktop_config.json`, key `mcpServers`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Live check      | The Desktop app process is running: all writes to its folders are blocked                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |

### 5.6 Codex adapter (R1)

| Concern       | Design                                                                                                                                                                                  |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Profiles      | `~/.codex`, or `CODEX_HOME` when set                                                                                                                                                    |
| Sessions      | `sessions/YYYY/MM/DD/rollout-*.jsonl`. Codex also keeps a SQLite index; spike M2 decides whether new files are picked up by a Codex re-scan or need a row inserted (an `sqlite` action) |
| Native import | For Claude Code to Codex, the adapter first tries Codex's built-in Claude importer through the `codex app-server` JSON-RPC interface, and falls back to writing files                   |
| Skills        | `~/.codex/skills/` and project `.agents/skills/`                                                                                                                                        |
| MCP           | `config.toml` tables `[mcp_servers.<name>]`, edited with `tomlpatch`. Transports: stdio only                                                                                            |
| Login         | `auth.json` is opened for the account only (e-mail, name and id from its ID token); no token is kept. The copy paths keep their denylist (section 15)                                                                                                                           |
| Resume        | `codex resume <id>`                                                                                                                                                                     |

**Compressed rollouts.** Codex can turn a rollout nobody touched for 7 days into `<name>.jsonl.zst`. It is the same session, with the same id: it is listed, searched, archived or not, forked and sent like any other. The rules are Codex's own: the plain file counts when both are there, a change writes the plain file and removes the compressed one, and a delete takes both. One that is damaged is listed by its id and reported, and hides no other session.

### 5.7 OpenCode, Cursor and Antigravity (R3)

All findings below come from [`docs/formats/`](formats/README.md), the source of truth for adapters. Read it before changing an adapter.

They were planned for R1 and moved when v0.1 shipped with Claude only (section 20.1). R3 built each one in the same order: test sessions, format report, reader, then writes.

- **Cursor and Cursor CLI (two adapters, `cursor` and `cursor-cli`).** Desktop: `state.vscdb` in `globalStorage`; the session list is the `composerHeaders` table (its `workspaceId` is the `workspaceStorage/<hash>` folder name, or `empty-window`); messages are JSON blobs addressed by sha256 (`agentKv:blob:<hash>`) and listed in a protobuf field of `composerData.conversationState`. Since 3.35.11 the app keeps a folder per chat in `~/.grok/agent-host-daemon/sessions/` instead and leaves the old copies: both are read, and a chat in both is listed once, from where it was used last. When blobs can't be decoded, messages come from the `agent-transcripts` text mirror. The `agent` / `cursor-agent` command is the Grok Build CLI and keeps its sessions in `~/.grok/agent-host/sessions/<id>/session.sqlite`; it shares no store, id or login with the desktop app, only the layout of a session's folder (`adapters/sdk/cursor_host.py`). Never export `blobEncryptionKey` or `speculativeSummarizationEncryptionKey`.
- **OpenCode.** One SQLite database, `~/.local/share/opencode/opencode.db`: `session_v2` and `session_message` (ordered by `seq`, JSON `data`). The CLI and the desktop app share it through one background service. The same database holds the `credential` table, so the adapter uses an explicit table allow-list and never selects `credential.value`. Gate on the latest `migration.id` (75 seen).
- **Antigravity and Antigravity CLI (two adapters, `antigravity` and `antigravity-cli`, sharing one reader module).** Sending a session to Antigravity writes it into one of the two folders only; the user picks the target. Antigravity 2.x is not a VS Code fork. Each conversation is a SQLite file `conversations/<id>.db` with protobuf blobs; the plain-JSON transcript `brain/<id>/.system_generated/logs/transcript.jsonl` is the practical way to read messages, and `conversation_summaries.db` (FTS5) gives the list. Desktop uses `~/.gemini/antigravity`, the `agy` CLI uses `~/.gemini/antigravity-cli`; both share `~/.gemini/config` (projects, MCP, skills, workflows) and one Google login in the OS keyring. A conversation without a transcript is listed as "content not supported yet". Of the Electron folder `~/.config/Antigravity` only `app_storage.json` is read, for the address that signed in last. A conversation is kept twice, as steps and as a transcript, and every change is made in both: the program and the model use the steps.
- **Codex accounts and surfaces.** One `~/.codex` serves the CLI and the ChatGPT desktop app (which runs a bundled copy of the same Codex as an `app-server`). Each `CODEX_HOME` folder is one profile (default `~/.codex`, plus `~/.codex-*` and user-added folders). The login in `auth.json` names the account (e-mail and name from its ID token, id from `tokens.account_id`, the same id every session's `session_meta.creator_account_id` records); without a usable login, `creator_account_id` is shown as an id. The desktop's `sqlite/codex.db` also lists ChatGPT cloud threads that have no local file; they are ignored. M2 still has to check what a desktop-created session looks like (none existed when inspected).
- **Third-party adapters:** `tether dev new-adapter <name>` creates a package from a template with the contract tests wired in.

**How each one can be written**

| Agent | Delete and rename | Fork, or take a session from another agent | How sure |
| --- | --- | --- | --- |
| OpenCode | Rows of `session_v2`, `session_message` and the tables that point to them; the `title` column | New rows, the same ones OpenCode's own `session import` writes (ADR-17) | High: the importer's source is public (MIT), and it shows every row |
| Cursor CLI | The session's folder; the title in `meta.json` and in `agentHost:listingProjection` | A new folder with sha256 message blobs and a protobuf root that lists them | Medium: the format is read, but no tool call has been seen |
| Cursor | The `composerHeaders` row and the `composerData:<id>` keys | The same blobs, plus `conversationState` and the headers, in a database the app writes all the time | Unknown: decided by a spike |
| Antigravity, Antigravity CLI | The conversation's database, its `brain/<id>/` folder and its annotation, which holds the title. Never the summaries database: Antigravity rebuilds it | A new database with protobuf `steps` (prompt, reply, tool result, system message) and the two transcripts | High: written conversations were opened and continued in `agy` 1.6.6 and the desktop app 2.39.0. The app lists a new one after a restart |

A **spike** writes a copied session into a sandbox profile, starts the agent, and checks three things: the agent lists the session, opens it, and answers a new message using what was said before. If one fails, the adapter does not declare `sessions.write`, the agent stays readable, and a handoff (section 9.3) is how a conversation continues there (ADR-18).

**Rules for agents that keep sessions in a database**

- **One database, many sessions.** A session is stamped by its own rows (`time_updated` and the last `seq` in OpenCode), not by the file. The file changes with every message in any session, and stamping by file would read all of them again each time.
- **Reading leaves nothing behind.** Opening a WAL database with `mode=ro` creates `-wal` and `-shm` files next to it, and fails when the folder is read-only, as in a container (checked on 29 December 2026). So: with no `-wal` file, open with `immutable=1` and read again if the file changed meanwhile; with one, open with `mode=ro`; in a read-only folder, read a temporary copy with mode 0600 that is deleted at once.
- **A snapshot never holds a credential.** OpenCode's database has the `credential` table, and Cursor's has `cursorAuth/*` and `secret://*` keys. For these files the engine keeps only the changed rows (section 8.2) and no full copy (ADR-19).
- **Deletes name every table.** They do not rely on the database's cascade, so each deleted row is in the snapshot and can be put back.

### 5.8 GitHub Copilot adapters: `copilot-cli` and `copilot` (later, read-only)

Two adapters, one per session store. `copilot-cli` covers three surfaces that share one store: the `copilot` command, the **GitHub Copilot app** (the desktop app for Windows, macOS and Linux) and the VS Code Copilot agent host. It is one agent, and each session gets a surface label, as Claude's do. `copilot` covers Copilot Chat in VS Code, which keeps its own files.

The store's layout comes from [formats/copilot.md](formats/copilot.md). The app was not installed on the machine inspected for that report: that it shares the store comes from GitHub's page [About GitHub Copilot session data](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/chronicle). The app's and the CLI's `client_name` values and the app's use of the MCP file come from third-party research. Everything marked TBV needs checking on a real install before the adapter is written.

| Concern    | `copilot-cli` design                                                                                                                                                                                                                                                                                                                        |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Profiles   | `~/.copilot`, or `COPILOT_HOME` when set (TBV). One profile serves the CLI, the app and the agent host                                                                                                                                                                                                                                      |
| Sessions   | `session-state/<id>/`: `workspace.yaml` (title, project, branch, surface) and `events.jsonl`. A folder without `events.jsonl` is an empty session and is skipped                                                                                                                                                                            |
| Records    | A `parentId` tree of typed events. `user.message`, `assistant.message` and the paired `tool.execution_*` events become UIR messages; everything else goes to passthrough. The file is streamed line by line, `model.*` and hook events are skipped without being kept, and the encrypted reasoning fields never reach a screen or the index |
| Surface    | FR-SES-18, from `client_name` in `workspace.yaml`: `vscode-agent-host` is VS Code (seen); `github/autopilot` is Desktop, meaning the Copilot app (TBV); `github/cli` is CLI (TBV); any other value is unknown                                                                                                                               |
| Skills     | `~/.copilot/skills/` and project `.github/skills/` (TBV)                                                                                                                                                                                                                                                                                    |
| MCP        | `~/.copilot/mcp-config.json`, key `mcpServers`, with `env` and `headers` values masked. The app writes its servers to the same file (TBV)                                                                                                                                                                                                   |
| Never read | `config.json`, tokens, the OS keyring and `logs/`. Nothing depends on `session-store.db`                                                                                                                                                                                                                                                    |
| Live check | `events.jsonl` written in the last 10 seconds and no `session.shutdown`                                                                                                                                                                                                                                                                     |
| Resume     | `copilot --resume <id>` in the session's `cwd`. How to reopen a session in the app is TBV                                                                                                                                                                                                                                                   |

GitHub syncs sessions run on the user's machine to their account by default; Tether.ai reads the local copy only. Deleting a session folder also leaves its rows in `session-store.db`, so a later delete feature for Copilot must handle both the database and the synced copy.

`copilot` reads VS Code's `chatSessions/*.jsonl`, an append-only patch log (kind 0 snapshot, kind 1 set at a path, later kinds TBV). It lists sessions from the snapshot and the folder's `workspace.json`, and reads messages only once a real chat has been inspected, so its capability list excludes message reading until then.

## 6. UIR specification

UIR 1.0 is a JSON document defined by Pydantic models in `domain/uir.py`. CI exports it to `schemas/uir-1.0.json`. It is the only format the transfer engine and the session viewer work with.

### 6.1 Schema

```python
class UIRSession(Model):
    uir_version: Literal["1.0"] = "1.0"
    id: str                                   # session key
    source: UIRSource                         # agent, agent_version, native_id, paths
    title: str | None; cwd: str | None
    account: AccountInfo | None
    created_at: datetime; updated_at: datetime
    messages: list[UIRMessage]
    passthrough: list[RawRecord] = []         # native records not mapped
    dropped: list[DroppedItem] = []           # filled by the normaliser

class UIRMessage(Model):
    id: str; parent_id: str | None            # tree: forks and retries keep branches
    role: Literal["user", "assistant", "system", "tool"]
    timestamp: datetime | None
    model: str | None
    blocks: list[Block]
    usage: Usage | None                        # input/output/cache tokens if recorded
    native: RawRecord | None                   # original record, for same-agent rebuild

Block = Annotated[TextBlock | ToolCallBlock | ToolResultBlock
                  | ThinkingBlock | ImageBlock, Field(discriminator="type")]

class ToolCallBlock(Model):
    type: Literal["tool_call"]; call_id: str; name: str; input: dict[str, Any]
class ToolResultBlock(Model):
    type: Literal["tool_result"]; call_id: str; output: str | list[Block]; is_error: bool
class ThinkingBlock(Model):
    type: Literal["thinking"]; text: str; signed: bool   # signed = provider-locked
class ImageBlock(Model):
    type: Literal["image"]; media_type: str; path: str | None; data_b64: str | None

class DroppedItem(Model):
    message_id: str; block_type: str
    reason: Literal["provider_only", "unmapped_tool", "unsupported_media", "pruned"]
    action: Literal["removed", "converted_to_text"]
```

### 6.2 Rules

- **Active path.** The messages form a tree. The viewer and the transfer engine use the active path: the chain from the root to the newest leaf. Other branches stay in the UIR and are shown as collapsed forks.
- **Pairing.** Every `tool_call` must have one `tool_result` with the same `call_id` later on the active path. The validator `uir.validate()` enforces this after pruning and before any write (FR-SES-09).
- **Token estimate.** Where usage is not recorded, tokens are estimated as characters divided by 4 and labelled "estimated" in the UI.
- **Versioning.** Adding optional fields is a minor change (1.x). Removing or renaming a field is a major change with a migration function `uir.migrate(doc)`.

### 6.3 Tool mapping

Agents name their tools differently. Mapping tables live in `transfer/maps/<source>__<target>.yaml`:

```yaml
# claude__codex.yaml (names to confirm in spike M2)
tools:
    Bash: { to: shell, args: { command: command } }
    Read: { to: text } # no direct equivalent: render as text
default: text # unmapped tools become a text block
```

- A mapped tool call keeps its structure under the target's name and argument names.
- An unmapped call becomes a text block such as "Ran tool `Read` on `src/app.py`", with its result summarised and capped at 4,000 characters. It is recorded as `converted_to_text`.
- Signed thinking blocks are removed and recorded as `provider_only`. Unsigned thinking is removed by default, or kept as text when the user asks.

## 7. Indexing and search

The index is a disposable SQLite cache at `~/.tether/index.db`. It holds metadata for every session, skill and MCP server, plus a full-text index of message text. A scanner fills it, a file watcher keeps it fresh, and FTS5 answers search queries.

### 7.1 Schema

```sql
PRAGMA journal_mode = WAL;  PRAGMA synchronous = NORMAL;   -- cache: speed over durability

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);       -- schema_version, last_full_scan

CREATE TABLE profiles (
  id TEXT PRIMARY KEY, agent TEXT, kind TEXT, root TEXT, title TEXT,   -- the account's name, or Account1, Account2...
  account_uuid TEXT, org_uuid TEXT, email TEXT, display_name TEXT,
  agent_version TEXT, writable INTEGER, detected_at TEXT);

CREATE TABLE sessions (
  key TEXT PRIMARY KEY, agent TEXT, profile_id TEXT REFERENCES profiles(id),
  native_id TEXT, title TEXT, cwd TEXT, created_at TEXT, updated_at TEXT,
  message_count INTEGER, size_bytes INTEGER, est_tokens INTEGER,
  preview TEXT,         -- the latest message on one line, at most 160 characters (the list shows it under the title)
  models TEXT,          -- JSON array
  sources TEXT,         -- JSON array of SessionSource
  fingerprint TEXT, hidden INTEGER,
  shared_by TEXT, shared_at TEXT,   -- copied from history.db shared_imports (section 9.5)
  indexed_at TEXT);
CREATE INDEX sessions_by_updated ON sessions(updated_at DESC);
CREATE INDEX sessions_by_profile ON sessions(profile_id, updated_at DESC);
CREATE INDEX sessions_by_cwd ON sessions(cwd);

CREATE VIRTUAL TABLE messages_fts USING fts5(
  text, session_key UNINDEXED, message_id UNINDEXED, role UNINDEXED, ts UNINDEXED,
  tokenize = 'unicode61 remove_diacritics 2');
-- which rows of messages_fts are a session's: that table can only be searched by its text
CREATE TABLE message_rows (session_key TEXT PRIMARY KEY, first_row INTEGER, last_row INTEGER);
CREATE INDEX message_rows_by_last ON message_rows(last_row);

CREATE TABLE skills (key TEXT PRIMARY KEY, agent TEXT, profile_id TEXT, scope TEXT,
  project TEXT, name TEXT, description TEXT, path TEXT, content_hash TEXT, indexed_at TEXT);
CREATE TABLE mcp_entries (key TEXT PRIMARY KEY, agent TEXT, profile_id TEXT, scope TEXT,
  source TEXT, name TEXT, transport TEXT, plugin TEXT, place TEXT, spec_masked TEXT, spec_hash TEXT, indexed_at TEXT);
```

If `meta.schema_version` does not match the code, the app deletes `index.db` and rebuilds it. No migrations are needed for a cache.

### 7.2 Scanner

1. For each profile, the adapter's `list_sessions` yields `SessionMeta` with a fingerprint. What each session file and Desktop pointer said is remembered in memory by inode, size and time (`adapters/sdk/file_scans.py`): an unchanged file is not opened, and of a transcript that grew only the new lines are parsed, provided the 4 KB before them are still the same.
2. The scanner compares fingerprints with the `sessions` table. It deletes rows whose sources are gone, and reads only new or changed sessions, newest first.
3. A session is read by the adapter's `read_session`, on the thread that scans. An adapter that would have to search for the session by its id also has `read_listed`, which takes what `list_sessions` just gave. Without it, each read would take longer the more sessions there are.
4. Text extraction for FTS: user and assistant text in full; tool call names and inputs capped at 2,000 characters; tool results capped at 4,000 characters (`[index] tool_output_max_chars`).
5. What was read is written every half second, or every 8 million characters, in one short transaction: with one for each session, storing takes most of a first scan. Nothing holds the database while a file is read, so the list fills as the first scan goes (`index.changed` at most every 2 seconds) and the watcher and requests can write.
6. A session that takes more than half a second to read, and that its agent keeps writing to, is read again only after ten times as long as the last read took. Meanwhile its list entry (title, times, counts) is brought up to date on every scan, and its fingerprint is stored with the prefix `later:`. The watcher reads the text once the time has come, and so does the first scan after a start. Search can lag behind such a session for that long; the session's own page reads the file and does not.
7. Skills and MCP entries are rescanned every time: they are small.
8. The `archived` flag of sessions left alone is brought up to date on every scan. Claude Desktop records an archive in the session's pointer and in `archived-sessions.idx`, one after the other, so a scan can fall between the two; a flag that flipped counts as a change, so the UI refreshes.

### 7.3 Watcher

- `watchfiles` watches each adapter's declared watch roots.
- Events are debounced for 1 second, mapped to the owning profile, and turned into a targeted rescan of those paths.
- After each batch and on each quiet second, the text the scanner put off is read when its time has come (7.2, step 6).
- The "In use" tag of the list and the session page does not wait for the index: `GET /api/sessions/in-use` looks at when each session's own file was last written (20 seconds, `services/in_use.py`), and the page asks every 5 seconds while it is in view. A scan can take longer than that window, and a container cannot see the agents' processes.
- Each change emits an `index.changed` event on the server's event stream, so the UI refreshes (section 11).
- If the watcher cannot run (for example, too many inotify watches, or a database error), the app falls back to a full fingerprint scan every 60 seconds and shows a notice. Every 30 seconds it opens a new connection to the index and tries to watch again; when that works the notice goes away (`watcher.recovered`), so one failed batch does not leave file watching off until a restart.
- A damaged `index.db` is repaired while the app runs. When the scan, the watcher or a request gets `SQLITE_CORRUPT`, the app checks the whole index (the error can be about `history.db`), copies an empty index over it in one transaction, so the connections that have it open go on, and scans everything again. The request answers `503 INDEX_REBUILDING`. An index damaged again within 10 minutes is left as it is, and the notice says to look for another copy of the app. Commands repair it too.
- When the repair above gave up or failed, the notice (`index_damaged`) has a button, **Rebuild the index**, which calls `POST /api/system/index/rebuild`: it empties the index and starts file watching again at once if it had failed. The button is shown only while the index is damaged; a scan that failed for another reason (`scan_crashed`) has none. It changes no agent file, so read-only mode allows it. `GET /api/system/status` answers, with its counts at zero, when the index cannot be read and the repair gave up: the notice and its button come from there.
- Only an `index.db` that cannot be opened is deleted. A file that is locked or on a failing disk (`OperationalError`) is left alone and the command that met it fails: the server and the command-line tool share the file, and deleting it would pull it out from under the other one.

### 7.4 Search

- The query box accepts plain words, `"exact phrases"`, and filters such as `agent:codex`, `account:me@x.com`, `project:myrepo`, `after:2026-11-01`, and `role:user`, `role:assistant` or `role:tool` (repeat it for several), which narrows whose messages the words are looked for in ("Who said it" on the search screen). A title or folder match is not a message, so `role:` does not remove it.
- While a filter is typed, the box suggests what it can be. `GET /api/search/filters` (`index/filter_values.py`) gives the agents, accounts and project folders of every session the search covers, the archived ones included, each written as a person would type it: an agent's id, an account's e-mail (its name when it has none) and a folder's name. The number beside a value is the sessions that filter alone finds, so it uses the same matching rule as the filter. `after:` suggests today and the last 7, 30 and 90 days, `role:` its three values, and an empty box or the first letters of a filter's name suggest the filters. The web app cuts the text into pieces as `index/query.py` does (`web/src/lib/suggestions.ts`). A value with a `"` in it is left out, because the box cannot write it.
- `project:`, `account:` and the title and folder search ignore case for every letter. SQLite's own `lower()` changes A to Z only, so `index/db.py` registers one that handles `É` as well.
- Filters become SQL `WHERE` clauses on `sessions`; words become an FTS5 `MATCH` expression with user input escaped.
- Results are ranked by `bm25()`, grouped by session (best 3 hits per session), with `snippet()` highlights of 12 tokens.
- Selecting a hit opens the session viewer scrolled to `message_id` (FR-SES-03).
- Title and path search use `LIKE` on `sessions` and are merged above the text hits.
- The response also says what the results hold, so the screen can offer to narrow them. Each result has `match_count`, the messages of that session that match (`hits` holds only the best three), and the response has `matches`, the total over all pages, and `facets`: the agents and the project folders of the matches, each with a count (the matching messages, or 1 for a session found only by its title), the biggest first, at most 10. A facet is counted with every filter but its own, so choosing one agent leaves the other agents on offer. The search reads the matches in one scan and cuts snippets and loads session details only for the page asked for, which keeps it under the 500 ms of NFR-PERF-02.

## 8. Write engine and safety layer

The write engine is the only code that changes agent files. It takes a `WritePlan`, runs it in six steps, and leaves one of two results: fully applied and journaled, or fully restored. A guard failure stops it before anything is touched.

&#91;embedded content: Write path · 6 steps, 3 failure outcomes\]

A failure at apply or verify restores every file from the snapshot. A crash mid-write is recovered the same way at the next start-up.

### 8.1 Guards (step 2)

Run once when the plan is built, and again just before apply:

- **Live check.** For every profile in `plan.guards`, the adapter's `live_status()`. A guard with `sessions` (a change to those sessions, or an empty list for one that only makes new ones) is refused only when a transcript of those sessions changed in the last `live_window_seconds`; a running agent, or a pid or session file naming the session, is a caution on the plan (FR-SAFE-03), shown first in the preview's "Points to consider". A guard without `sessions` (settings, MCP servers and skills) is refused for any agent process, lock file or recent write.
- **Hash check.** Every `replace` and `delete` action's `expected_hash` must equal the file's current SHA-256. Any difference raises `HASH_CONFLICT`.
- **Path check.** Every resolved path must be inside a profile root, a project folder named in the plan, or the data folder. Symlinks are resolved first.
- **Mode check.** Read-only mode or an expired plan stops here. An untested agent version does not stop it, and says nothing.

### 8.2 Snapshots (step 3)

```text
~/.tether/snapshots/<op-id>/
├── manifest.json                      # holds each path's mode and mtime
└── files/<sha256-of-original-path>   # byte copy, readable by the owner only
```

```json
{
    "format": 1,
    "op_id": "op_01J…",
    "created_at": "2026-12-08T14:00:00Z",
    "entries": [
        {
            "path": "/home/me/.codex/config.toml",
            "existed": true,
            "sha256_before": "…",
            "sha256_after": null,
            "mode": 420,
            "blob": "files/3fa1…"
        }
    ]
}
```

- Files that will be created are recorded with `existed: false`, so rollback deletes them.
- SQLite files are copied with the SQLite backup API, never with a byte copy.
- **Rows** (`engine/rows.py`). An agent writes to its database all the time, so the whole file is not what goes back. The statements are first run on a temporary copy, and the rows they change (table, key, before, after) are kept in the entry's `rows`. Rollback and undo touch only these: a deleted row is inserted again, an added one is deleted, and of a changed one only the columns the change set are written. A row or column the agent changed again since is a conflict. The full copy is still taken; it goes back whole only when `rows` is null (an older snapshot, or statements that could not be tried) or when the database is gone.
- **Databases with credentials** (R3, ADR-19). The adapter marks the file, and the engine keeps `rows` and no full copy. If the rows cannot be worked out, the change is refused.
- **Rows that others use** (R3). A session written into a new folder also adds the row of its project. Such a row is added only if it is missing (`INSERT OR IGNORE`), and undo leaves it when other sessions have come to use it. A row the change made itself counts as changed when the agent has added rows to it since: the person went on with the session, so undo asks first, as it does for a transcript.
- **Moves** (R3, ADR-21). A `move` action renames a file on the same file system, and `rmdir` removes a folder only if it is empty. Nothing is copied: the manifest keeps both paths of a move, and undo makes the folders again and renames the files back. Undo of such a change never removes a folder that holds a file.
- **A database the write made.** A change made to it later, and undone, leaves its rows in other bytes. Undo compares such a file by what it holds, so the change that made it can still be undone.
- **Logs** (`FileAction.log`). Codex adds lines to the end of `session_index.jsonl`. When such a file still starts with what the write left there, undo puts back the old content and keeps the lines added since.
- The snapshot folder and its manifest are written and flushed before step 4 starts. `sha256_after` is filled in at commit and used by undo.

### 8.3 Apply (step 4)

1. Take the global write lock and insert the operation into the journal with status `applying`.
2. Run actions in plan order. `create` and `replace` write to `.<name>.tether-tmp` in the same folder, `fsync` it, `os.replace` it over the target, then `fsync` the folder. `delete` removes the file (its copy is already in the snapshot). `copytree` copies into a temporary sibling folder, then renames it into place.
3. `sqlite` actions run in one `BEGIN IMMEDIATE` transaction with a 2-second busy timeout. A busy database counts as live.
4. Any exception stops the run and starts rollback.

### 8.4 Verify and rollback (step 5)

- The plan's `VerifySpec` names an adapter and a ref. The adapter reads the result; for sessions the engine checks message count and block types against what the plan expected. For configs it re-parses the file.
- **Rollback:** restore each manifest entry in reverse order (restore copies, delete files that did not exist), check each hash against `sha256_before`, and set the journal status to `rolled_back` with the error.

### 8.5 Journal

```sql
-- history.db
CREATE TABLE operations (
  id TEXT PRIMARY KEY,             -- ULID, sorts by time
  kind TEXT, title TEXT,
  status TEXT CHECK (status IN ('applying','applied','failed','rolled_back','undone')),
  plan_json TEXT, snapshot_id TEXT, result_json TEXT, error TEXT,
  undo_of TEXT REFERENCES operations(id),
  started_at TEXT, finished_at TEXT);
CREATE INDEX operations_by_time ON operations(started_at DESC);
```

`plan_json` leaves out whatever may hold a secret (FR-SAFE-09): file contents, SQL parameters and preview diffs. It keeps each file's path and SHA-256. Rollback and undo read the snapshot, never the journal.

### 8.6 Crash recovery

At start-up, before the API opens, the engine finds every operation still `applying`. For each one it runs rollback from its snapshot, sets the status to `rolled_back` with the error "interrupted", and the UI shows a notice. If a snapshot is missing or damaged, the operation is marked `failed` and the notice lists the affected paths for manual checking.

### 8.7 Undo, trash and retention

- **Undo** builds a new plan from the snapshot: for each entry, put back the "before" state. Its guards expect each file's current hash to equal `sha256_after` (databases and logs: section 8.2). If a file has changed since, the user sees which file and may force the undo. The new operation records `undo_of` (FR-SAFE-06).
- **Trash** is the list of `delete` operations whose snapshots still exist. The web app lists them but offers no restore; `tether undo` does it.
- **Retention.** A daily job, also run by `tether gc`, deletes snapshots older than `retention_days`, then the oldest ones until the total is under `retention_gb`. It never deletes the snapshot of an operation that is `applying` or `failed` (FR-SAFE-08).

### 8.8 Fault injection

When the variable `TETHER_FAULT` is set (tests only, ignored in release builds unless `TETHER_DEV=1`), the engine raises or exits at a named point, such as `after_snapshot`, `after_action:2` or `before_commit`. The fault suite runs every point and checks that the disk ends either fully applied or byte-identical to the start (AC-10).

The points, in order: `after_snapshot`, `after_start`, `after_action:N` (after each action), `after_record`, `before_commit`, and `in_rollback`. A `:exit` suffix ends the process at once, as a crash would; `:raise` (the default) raises an error the engine must survive.

### 8.9 Several sessions at once (R3, FR-SES-16)

Up to 100 sessions, one page of the list, can be selected.

- **Delete** is one plan: one preview, one snapshot, one undo. It is applied whole or not at all. A session written to in the last seconds is left out and named in the preview, so it does not block the others.
- **Transfer** and **handoff** are one plan per session, run one after the other by one job. A session that fails is reported and does not stop the rest. The operations share a `batch` id in the journal (in the plan's `provenance`), so `tether undo <batch>` takes back all of them, and each can still be undone alone. The preview keeps what the plans say, not the plans: a hundred conversations would not fit in memory. Each plan is made again when its turn comes, and only when its session has the same fingerprint as in the preview.
- **Export** is a zip with one Markdown or UIR file per session. It changes nothing. A session that cannot be read is named in `not-exported.txt` in the zip.
- The filters of the session list depend on each other, in any order: each offers only the values that would find something with the other filters that are on, so with the agent Claude chosen the account filter lists Claude's accounts. A filter is not narrowed by its own values, because several can be ticked. A chosen value that no longer fits stays in its menu without a number, so it can be taken off; a period that reaches no session is not offered, and "Shared with me" is off when none fits. The sentence under the title and the agents in the rail stay about everything on the computer.
- In the web app, "Select sessions" puts a checkbox before each row and a bar above the list with Export, Send and Delete. What is ticked counts only while its row is in the list, so a filter never leaves a hidden session in a change. Sending shows a line for each session, before and after. When that dialog closes, a toast offers "Undo" for all of them for 5 seconds, as for any other change (section 13.4).
- The preview says how much disk space the snapshot needs, and the plan is refused (`NO_SPACE`) when there is not enough, with 8 MB to spare. The guards do this for every plan, not only for several sessions.

## 9. Transfer engine

A transfer is a plan like any other write. `TransferService` builds the plan from the source session, and the write engine applies it. Both modes, raw and handoff, end with a new native session in the target agent that the user resumes there.

### 9.1 Request

```python
class TransferRequest(Model):
    session_key: str
    target_agent: AgentId; target_profile_id: str
    mode: Literal["raw", "handoff"] = "raw"
    cwd: Path | None = None                 # FR-SES-13 path remap
    remap_tool_paths: bool = True
    keep_unsigned_thinking: bool = False
    handoff_output: Literal["session", "file"] = "session"   # file = HANDOFF.md
    handoff_summariser: Literal["rules", "model"] = "rules"
```

### 9.2 Raw transfer pipeline

1. **Read.** The source adapter returns the `UIRSession`. Only the active path is kept.
2. **Normalise.** The normaliser applies the tool map for the agent pair (section 6.3), removes provider-only blocks, and appends each change to `dropped`.
3. **Remap.** If `cwd` is set, the session's working directory changes, and path prefixes inside tool inputs and outputs are rewritten from the old root to the new one.
4. **Validate.** `uir.validate()` checks tool-call pairing and required fields.
5. **Plan.** If the target has `sessions.import-native` for this source, the adapter plans a native import (Codex's Claude importer). Otherwise it plans file writes with `plan_write_session`.
6. **Apply.** The write engine runs the plan (section 8).
7. **Verify.** The target adapter reads the new session back. The engine compares message counts and block types with the plan's expectation.
8. **Report.** `TransferReport`: new session key, resume command, counts by block type, the `dropped` list, warnings.

*Desktop target.* A Claude Desktop account lists sessions by pointer files (section 5.5), so a transfer to one writes the transcript in the Claude Code store, as for Claude Code, and one pointer in the account's folder: the new session id, the transcript id, the folder, the title and the time, with the model and effort of a pointer the account already has, and the permission mode `default` (asks before it acts) whatever the account uses, not archived, and none of the account's connectors or published work. The plan guards both profiles, so the index reads the new session from the store at once and shows it listed in that account only. Undo deletes both files.

*Times.* A session written here is new in the target: its own time is the time of the write, so it is listed first. Codex: the rollout's `session_meta` timestamp, and the `threads` row's `created_at`, `updated_at` and `recency_at` (a send again moves `updated_at` and `recency_at`, not `created_at`), which Codex lists by. Claude Code: a last `system`/`turn_duration` record carrying the write time, the record Claude Code itself ends a turn with, and the file time. The messages keep their own times, which are history.

*What is shown.* A tool call and its result are never text in the conversation. Claude Code, OpenCode, Antigravity and the Cursor CLI get each call they can hold as a real call, which they show in their own folded way or not at all; Codex, which keeps nothing it cannot run, gets it as context that only the model reads. What the agent was told by its program is context of the same kind (in Claude Code the result of a call named `earlier_context`, never a message under the user's role). The findings are in `docs/formats/`.

### 9.3 Handoff (R3, FR-SES-12)

A handoff replaces the long history with one short brief. It is the better choice for very long sessions, for agents with small context windows, and the only one for agents Tether.ai can't write to.

- **Rules summariser (default, no network).** It extracts the first user message as the goal; the last 3 user requests; files touched, from write and edit tool inputs; commands run, from shell tools; the last error output; and the last assistant message as the current state. Text the agent added to a message (reminders, command output) is left out, as in the previews. The result is a Markdown brief of at most 8,000 characters, and the person can edit it before anything is written.
- **Model summariser (optional).** It sends the active path as text, trimmed to `max_input_chars`, to the provider set in `[handoff]` (Anthropic, or any OpenAI-compatible URL, which covers OpenAI and local models), with the API key taken from an environment variable. Thinking and pictures are not sent; long tool calls and outputs are cut; when the text is too long, the first request and the latest messages stay. It takes two steps. The **check** sends nothing and shows the address, the model, the exact size, the messages left out and how often each text to hide was found (section 9.5); it gives a fingerprint of all of that. The **send** needs that fingerprint, so another text to hide, another provider or a session that went on asks again. One yes is one request: no retry and no redirect. From the CLI the question is asked each time, and `--yes` does not answer it. When the model writes nothing (a timeout, a refusal, a wrong key, an answer that was cut off), the brief of the rules stays and the reason is shown.
- **Output.** `session` creates a new native session in the target with the brief as its first user message. `file` writes `HANDOFF.md` in the project folder, through the engine like any other write; a file that is already there is shown as a diff. Both end with the command that starts the target agent in that folder (`start_command` of the adapter), so an agent that can't take a session still gets the brief.
- **Same agent.** Unlike a raw transfer, a handoff may stay in the same agent: it is a fresh start for a session that grew too long.
- **Container.** Project folders are mounted read-only there, so `file` is refused with the reason, and the brief can be copied or downloaded.

### 9.4 Path remap (FR-SES-13)

Rewriting has worked since 0.2.0 where a session changes place: a transfer (the `cwd` option), a session that ran in a Claude Code worktree, and a shared session added to a local folder. R3 makes it general:

- **Fork into another folder.** The same agent gets a copy of the session that belongs to the new folder (`tether fork --cwd`). It is what a person needs after moving or cloning a project.
- **The folder is typed and checked**, as for shared sessions: it has to exist. Tether.ai suggests no folder.
- **The preview counts** the values that were rewritten.
- **Several sessions** of one project can go to one new folder (section 8.9).

Rules, unchanged: the old folder is replaced wherever it is a whole path or the start of one (`/home/dana/api/src/x.py`, but not `/home/dana/api2`), in string values only. Remap never touches the source session.

### 9.5 Session sharing (FR-SHR)

Sharing is a transfer split in two: the sender's half writes the source session to a package file, and the receiver's half reads that file as the source of a normal transfer. The people sharing trust each other and usually work on the same repository, so the design aims for low friction: no accounts, no server, no approval steps beyond the usual plan preview. Tether.ai never sends the file anywhere.

#### Package format

A package is a zip file with the `.tether` extension:

```text
fix-flaky-oauth-refresh-test.tether
├── manifest.json        # always first in the archive
├── session.uir.json     # UIRSession, including each message's native record
└── media/<sha256>.<ext> # images referenced by ImageBlock.path
```

```python
class RepoInfo(Model):
    remote_url: str                  # as in .git/config, credentials stripped
    remote_key: str                  # normalised: "github.com/acme/billing-api"
    branch: str | None; commit: str; dirty: bool

class PackageManifest(Model):
    format: Literal[1] = 1
    uir_version: str                 # "1.0"
    package_id: str                  # ULID
    shared_by: str                   # display name only, never an email unless typed
    shared_at: datetime
    note: str | None                 # optional message from the sharer
    source: UIRSource                # agent, agent version, native id
    title: str | None
    cwd: str | None                  # the sharer's working directory
    repo: RepoInfo | None
    counts: dict[str, int]           # messages, tool calls, images
    redactions: int                  # texts the sharer hid
    files: dict[str, str]            # archive path -> sha256
```

- Native records travel inside the UIR (`UIRMessage.native` and `passthrough`), so importing into the same agent rebuilds the original records, including signed thinking blocks.
- `shared_by` comes from `[sharing] display_name` in `config.toml`, or `git config user.name` when unset. The sharer can edit it in the share dialog.
- A package holds exactly one session. Several sessions are shared as several files.

#### Share (sender)

1. `SharingService.build(session_key, options)` reads the session with the source adapter, keeping the whole message tree.
2. If the working directory is a git repository, it fills `RepoInfo` with read-only `git` commands: `remote get-url origin`, `rev-parse HEAD`, `branch --show-current`, `status --porcelain`. Credentials in the remote URL (`https://user:token@…`) are stripped.
3. Hiding (FR-SHR-07) works on texts the sharer types, one on each line; nothing is guessed. `POST …/share/find` counts each text, the dialog shows the counts, and "Proceed" makes the package. Counting and hiding are the same walk (`services/hiding.py`), so what was counted is what is hidden:
   - A text is looked for as it was typed, and as JSON writes it once and twice, because agents keep JSON inside the texts of their JSON (a tool's arguments, a printed transcript). Overlapping finds are hidden as one.
   - It is hidden in values, in the names of an agent's record or a tool's input (Claude Code keeps file backups by path), in a number that is exactly the text, in the repository line and in the note. The name it is shared as stays as typed.
   - It stays, and is counted as `left`, in what the session would break without: in the UIR a message's `id`, `parent_id`, `role` and time and a block's `type` and `call_id`, in the native records the same facts under the agent's own names (`uuid`, `parentUuid`, `payload.id`, `payload.call_id`, ...), names of letters only (`message`), and, for a text under 8 characters, a picture written as text. The fields are named by their exact place, so a field called `id` inside a tool input is hidden like any other text.
   - Before the package is written, everything it would carry is searched once more without any of these rules. A text that nothing had to be left for and that is still there stops the package (`PACKAGE_INVALID`).
4. The session in the package is read back before the package is handed over. When its links are broken (`uir_rules.broken_links`: two messages with one id, an id that was hidden, parents that lead back to where they started) or its active path is not as long as the original's, no package is made and the person is told (`PACKAGE_INVALID`). A tool call without a result is not a broken link: an interrupted session has one.
5. The package is streamed to the client as a download. No agent files change, so this is not a write plan and does not go through the engine. The CLI writes it to the path given with `-o`.

#### Open (receiver)

1. The client uploads the file to `POST /api/packages`. The server checks the archive (size cap of 500 MB by default, entry paths inside the archive, no symlinks, manifest hashes match), then unpacks it into `~/.tether/inbox/<package_id>/`.
2. The UIR is validated and, if needed, migrated with `uir.migrate()`.
3. The person types the folder the session belongs to (below).
4. The web app shows the package screen. "Read first" opens the session in the normal viewer, marked "Not added to any agent yet". The viewer reads it from the inbox through a read-only `package` source, so search, export and prune preview work unchanged.

#### Choose the folder

- **Type it:** the person types the whole path, from `/` or `~`. When the preview is asked for, the plan checks that the folder is on this computer. When it is not, the plan is refused (`FOLDER_NOT_FOUND`, exit code 1 on the command line) and the web app says so under the field. Nothing is suggested, filled in or listed.
- **In a container:** the path is the host's. It is looked for in the mounted home; one outside it cannot be seen, and is refused.
- **On the command line:** `tether open` still names local clones. Candidates are the working directories of indexed sessions, the folders under `[sharing] project_roots`, and what is next to them; one matches when a remote in its `.git/config` normalises to the same `host/owner/repo`. `git cat-file` and `merge-base` say how it stands against the shared commit. Tether.ai never runs `fetch` or `checkout`.

#### Add to an agent

`POST /api/plans/import` with `package_id`, `target_agent`, `target_profile_id` and `cwd` runs the raw transfer pipeline (section 9.2) with the package as the source. Path remap (section 9.4) rewrites the sharer's working directory to the typed one. For the same agent as the source, the normaliser is skipped and the native records are rebuilt; for another agent, the tool map applies and the report lists dropped items. The result is a write plan like any other, with preview, snapshot and undo.

A package whose links are broken is refused here (`PACKAGE_INVALID`, exit code 1 on the command line): versions up to 0.2 hid the ids of Codex's tool calls, and adding such a package would keep only the last few messages. It can still be opened and read; the person is asked to have it shared again.

After apply, the sharing service records provenance in `history.db`, so it survives an index rebuild:

```sql
CREATE TABLE shared_imports (
  session_key TEXT PRIMARY KEY,    -- the new native session
  package_id TEXT, shared_by TEXT, shared_at TEXT,
  source_agent TEXT, repo_key TEXT, commit_sha TEXT,
  operation_id TEXT REFERENCES operations(id),
  imported_at TEXT);
```

The scanner copies `shared_by` and `shared_at` into the `sessions` row of the index, which drives the "Shared with me" filter and the label in lists and viewer (FR-SHR-06). Undoing the import operation deletes the session and its `shared_imports` row. Inbox folders are removed 30 days after the last import from them, by the same job that applies snapshot retention.

#### Sending a session again

A transfer (section 9.2) writes `transfers` in `history.db`, one row for each applied transfer, so that sending the same session to the same profile again finds the session it made (`transfers.previous`):

```sql
CREATE TABLE transfers (
  operation_id TEXT PRIMARY KEY REFERENCES operations(id),
  source_key TEXT, target_profile_id TEXT, target_key TEXT,
  content_hash TEXT,               -- of the transcript as Tether.ai wrote it
  transferred_at TEXT);
```

When the adapter can write over a session (`SessionReimporter.plan_reimport`: Codex and OpenCode) and the earlier target is still in the index, the plan replaces its transcript under the same id: no second session, and the closing note is written again, not stacked. A `content_hash` that no longer matches means the session was continued in the target, which the preview names as a caution. The guard asks for a quiet transcript for 20 seconds (`GuardSpec.window_seconds`), longer than the usual window, and a running agent is a caution. Undoing a transfer removes its row, so the one before it answers again.

The Codex adapter also writes the session's row in Codex's `state_5.sqlite` (`threads`, `INSERT OR IGNORE`, built from the rollout with the values Codex stores for such a rollout; an update rewrites only `cwd`, the title and the timestamps), as a `sqlite` action in the same plan, so undo restores it with the rest. The terminal and the desktop app list from that table with `useStateDbOnly`; without the row the session is only listed after `codex resume <id>`, and a row with an empty `preview` is left out, so a session in which nobody typed anything has its title there. A database that is missing, or whose `threads` table has a column the adapter cannot fill, gets no row.

## 10. Skills, MCP services and shared history

**Shared configuration files.** Skills and MCP servers are modelled per **configuration file**, not per agent. Each adapter declares the files it reads (`config_sources`), and the services merge agents that declare the same file into one column, labelled with every agent that uses it (for example "Antigravity + Antigravity CLI" for `~/.gemini/config/mcp_config.json`, "Cursor + Cursor CLI" for `~/.cursor/mcp.json`). A change is one plan on one file, and it shows under every agent that reads that file. Files that only one app reads (Antigravity's per-app `builtin/skills/`, the CLI's `hooks.json`) stay in that agent's own column. Claude is the reverse case: one agent, two MCP files (Claude Code's `~/.claude.json` and Desktop's `claude_desktop_config.json`), so it gets two columns.
Both services follow one pattern: collect entries from every adapter, group them by name into a matrix, and turn user actions into write plans. Skills are copied as folders. MCP servers are converted through the neutral `McpServer` model.

### 10.1 Skills service

- **Plugins and built-in skills.** A skill of a plugin is named `<plugin>:<name>`, as both agents name it, and the skills of a group of plugins (the installed ones, or those of one claude.ai account) share a column. They and the ones Codex has built in are view-only. A skill is read again only when the size or time of one of its files changed, as every scan lists them.
- **Matrix.** Rows are skill names; columns are profiles. A cell is `same` when its `content_hash` matches the row's most common hash, `differs` when it does not, and `absent` when the skill is missing (FR-SKL-02).
- **Copy plan.** One `copytree` action per target, or one `symlink` action when the user picks linking. An existing target folder with a different hash needs the user to tick "overwrite"; it is then snapshotted first.
- **Compatibility check.** Each adapter declares `skill_frontmatter_fields` and `skill_features`. Unknown front-matter keys or features become plan warnings (FR-SKL-05).
- **Delete plan.** One `delete` action per file of the skill folder, then the folder.
- **Sync groups (R3).** Section 10.3.
- **Editor (later, not in v0.3).** Saves through a `replace` plan, after validating that front matter parses and `name` and `description` are present.

### 10.2 MCP service

- **Read.** Each adapter's `read_mcp` converts native entries to `McpServer`. Keys the model does not know go into `extra`, so a write back to the same agent loses nothing.
- **Plugins.** A plugin that is on brings servers of its own (`adapters/sdk/plugins.py`): Claude's installed plugins, the ones claude.ai syncs for the account of the profile, and Codex's. They have the scope `plugin` and the name their agent shows (`plugin:<plugin>:<name>` in Claude). One group of plugins is one column. They are view-only, because the next update of the plugin replaces its files: edit, switch and delete are refused, and a copy gets the plain name. A server that runs from its plugin's folder is not copied.
- **Matrix.** Rows are server names; columns are profiles. Cells compare `spec_hash`, computed over the normalised server with `enabled` and secrets excluded, so the same server with different keys is still `same` (FR-MCP-02).
- **Masking.** A value is a secret when its key matches `(key|token|secret|password|auth|cookie)` (case-insensitive) or the value matches known prefixes or long high-entropy strings. Every environment and header value is masked, and so are secrets in `args` (the value after a flag such as `--token`, `NAME=value` with a secret-like name, known key formats) and in the `url` (a password, secret-like query values). The API and the index hold `••••` plus the last 4 characters, never the clear value. `POST /api/mcp/reveal` reads the one value asked for (`env`, `headers`, `args` by position, or `url`) from the agent's own config file and is logged without the value (FR-MCP-03).
- **Copy plan.** For each target: check the transport against the adapter's `mcp_transports` (block remote servers for Codex, FR-MCP-06); convert to the target shape; ask the adapter for a `replace` action that changes only the MCP section (FR-MCP-07).
- **Surgical writers.** JSON files: load, change only the `mcpServers` key, write with the file's detected indentation and key order. JSON with comments (OpenCode): the same on the text with its comments blanked out, so each position is one in the file; a server is changed key by key, and one that is removed takes only the note on its own line with it. TOML files: `tomlkit` document edits on `mcp_servers.<name>` tables only, so comments and other tables stay. The plan preview carries a unified diff of the whole file.
- **Name clash.** If the target already has a server with that name and a different spec, the user picks skip, overwrite, or rename to `<name>-<source-agent>`.
- **Health check (later, not in v0.3).** Uses the official `mcp` Python SDK client: start a stdio server or connect to a URL, call `list_tools` with a 15-second timeout, and return the tool names or the error. It runs only on user request and never at scan time.

### 10.3 Sync groups (R3, FR-SKL-07, FR-MCP-09)

A sync group keeps chosen skills, or chosen MCP servers, the same in several places. It is stored in `config.toml` (section 14.2): a name, the items, the profiles, and the `source`, the profile that holds the truth.

- **Nothing runs by itself.** A scan works out the drift and the screen shows it. "Fix drift" builds one plan for every cell that differs, with the usual preview and undo (ADR-20).
- **One direction.** The source wins. A change made in another place shows as drift and is never copied back.
- **Cells** are `same`, `differs`, `missing` or `not possible`, with the reason (a remote server for Codex, FR-MCP-06).
- **Nothing is deleted.** An item that only a target has stays. Taking an item or a place out of the group changes no file.
- **Secrets of MCP servers** are not compared, as in the matrix. A fix keeps the values a place already has and copies the source's only for keys it lacks. The preview masks both.
- **Plugin and built-in items** can't be in a group, because they are view-only.
- The Skills and MCP servers screens stay read-only except for this.

### 10.4 Shared history for Claude Code profiles (R3, FR-ACC-05)

People with several Claude Code profiles (`~/.claude`, `~/.claude-work`) can let them share one history: each profile's `projects/` folder becomes a link to one shared folder.

1. **Choose** two or more profiles, and the shared folder (`~/.claude-shared/projects` by default).
2. **Check.** Claude Code must be closed: this changes whole profiles, so a running agent is a refusal and not a caution. The folders have to be on one file system. A session that two profiles hold with different content is named, and the setup stops there.
3. **Preview and apply.** The transcripts move into the shared folder (`move`, ADR-21), then each `projects/` becomes a link. Nothing is copied, so the size of the history does not matter.
4. **Afterwards** a session no longer belongs to one profile. It is listed once and shows every profile that shares it.
5. **Undo** moves each transcript back to the profile it came from. Sessions made since then go to the first profile chosen (the output of a moved session follows that session), and the preview says so. While a profile that joined later still shares the folder, the first setup cannot be undone.

Two parts of the app have to follow the link: the path check of section 8.1, which would refuse a transcript outside the profile's folder, and the watcher, which does not follow links by itself. From a container the setup is refused with the reason, because the shared folder is not mounted there.

## 11. Backend API

The API is a FastAPI app served by Uvicorn on `127.0.0.1:8765`. Writes follow two steps: request a plan, then apply it by id. Long tasks run as jobs that report progress over Server-Sent Events. The OpenAPI document generates the web app's typed client.

### 11.1 Application structure

- `api/app.py`: `create_app(settings)` builds the app, mounts routers under `/api`, and serves `web/dist` for every other path, with fallback to `index.html`.
- Lifespan start-up: open both databases, run history migrations and crash recovery (section 8), load adapters, start the watcher and the job runner, and queue an index scan.
- Routers: `system`, `auth`, `sessions`, `search`, `transfer`, `skills`, `mcp`, `accounts`, `plans`, `operations`, `jobs`, `events`.
- Dependencies inject services; no router touches adapters, the index or the engine directly.

### 11.2 Authentication (single admin) and request checks

This section implements SRS section 8.3 (FR-AUTH-01 to 07) and NFR-SEC-01 to 04. Tether.ai has **one admin account**, like Portainer or Jenkins: one username and password that protect the whole app. There are no other users and no roles. Every `/api` route needs a signed-in admin except `/api/health` and the four routes that make signing in and out possible (`/api/auth/status`, `/api/auth/setup`, `/api/auth/login`, `/api/auth/logout`). This is a guard in front of the router, not a decorator on each route: it answers 401 before routing, so a route added later, or a path that does not exist, is protected without anyone remembering to. The web app is not under `/api` and is served to everyone, because the sign-in page has to load. There is no interactive API docs page (FastAPI's loads its code from a CDN, and this app talks to nothing outside); the OpenAPI document is at `/api/openapi.json`, behind the sign-in. Authentication is always on, including on `127.0.0.1`: another user of the same machine, or a process in another container, can't use the app without the password.

#### 11.2.1 First run: create the admin

```mermaid
sequenceDiagram
  actor U as User
  participant S as tether serve
  participant B as Browser
  S-->>U: No admin in history.db → console and log: create it at http://127.0.0.1:8765/setup
  S->>B: Opens http://127.0.0.1:8765/setup (local runs only)
  U->>B: Chooses a username and a password
  B->>S: POST /api/auth/setup {username, password}
  S->>S: Hash the password (Argon2id), store the admin
  S-->>B: Session cookie → /welcome
```

1. At start-up, if `history.db` has no admin, the server prints the address of the setup page to the console and the log, and opens it when it opens a browser. Every page of the web app leads to `/setup` until the admin exists.
2. `POST /api/auth/setup` needs only a username and a password: **the first one to ask becomes the admin**. Until 0.2.0 it also needed a one-time code printed in the terminal; that was dropped because many people who use Tether.ai do not read a terminal. What protects a fresh install instead:
   - The server listens on `127.0.0.1` only, and the Compose sample publishes its port there only, so other machines cannot reach it. `tether serve` warns when told to listen elsewhere, and says to create the admin first.
   - The Host and Origin checks (section 11.2.6) refuse a request made by another website open in the browser.
   - **Accepted risk:** another user or program on the same machine, or anyone who can reach a port that was opened on purpose, can create the admin first. The owner then sees a sign-in page instead of the setup page, and takes the account back with `tether admin reset-password`, which also ends every sign-in. Where that matters, unattended setup (below) creates the admin before the port opens.
3. The username is 3–32 characters (`[a-z0-9._-]`). The password is 12–256 characters and is checked against a small built-in list of common passwords. The web form shows a strength meter but enforces only these rules.
4. After setup, `/api/auth/setup` returns `409 ALREADY_SET_UP` forever.

**Unattended setup (Docker, scripts):** `TETHER_ADMIN_USERNAME` with `TETHER_ADMIN_PASSWORD_FILE` (a file holding the password, for example a Docker secret) creates the admin at start-up and skips the setup screen. The password is never accepted as a plain environment variable or flag, because those show up in `ps` and `docker inspect`.

#### 11.2.2 Sign in, sessions and sign out

- `POST /api/auth/login {username, password}` verifies the password with `argon2-cffi`'s `PasswordHasher` (Argon2id with its RFC 9106 low-memory defaults). If `check_needs_rehash()` is true, the stored hash is upgraded on that login.
- On success the server creates a **session**: 32 random bytes sent as the cookie `tether_session` (`HttpOnly`, `SameSite=Strict`, `Path=/`, and `Secure` whenever the request arrived over HTTPS). Only a SHA-256 of the session id is stored, in `history.db`, so a copied database can't be used to sign in.
- Sessions end after **12 hours without activity** or **30 days** in total, whichever comes first (both configurable). Activity refreshes the idle timer at most once a minute, to avoid a database write per request.
- `POST /api/auth/logout` ends the current session. "Sign out everywhere" in Settings ends all of them.
- Server-Sent Events (`/api/events`) use the same cookie, so the live stream closes when the session ends.
- The web app learns its state from `GET /api/auth/status` → `{setup_required, authenticated, username}` and redirects to `/setup` or `/login` when needed.

#### 11.2.3 Brute-force protection

- Failed logins are counted per client address and globally. After 5 failures from one address, that address waits 30 seconds, then the wait doubles at each further failure, up to 15 minutes. After 50 failures in an hour from all addresses, every login waits 15 minutes (`429 TOO_MANY_ATTEMPTS` with `Retry-After`).
- The check and the counting are one atomic step: a sign-in reserves a slot before any hashing, so parallel requests cannot all pass before the first failure is counted. Inside the free failures only that many attempts can be in flight; once an address is waiting, one at a time; and in-flight attempts count towards the global limit. At most 4 passwords are hashed at the same time, the rest queue.
- Addresses are grouped so the limits cannot be dodged cheaply: an IPv6 address counts as its /64 network, and an IPv4-mapped IPv6 address as the IPv4 one.
- Loopback is exempt from the global block, and its own failures do not count towards it: distributed guessing cannot come from the machine itself, and a person at the machine must not be locked out by strangers. Loopback still backs off like any other address. The exemption is for a direct connection only: a loopback request that carries `X-Forwarded-*`, `X-Real-IP` or `Forwarded` headers came through a proxy on this machine whose real client we were not told about, so it is counted under the key `proxied:127.0.0.1` and gets no exemption. A reverse proxy on the same machine must be listed in `trusted_proxies`, so that the real client address is used.
- Known limit: someone who can reach the server remotely can use up the global limit (50 failures an hour from different networks) and so keep every remote sign-in waiting. That costs the admin a wait, not access: signing in from the machine itself still works, and restarting the server (`docker restart` in Docker) clears the counters. The alternative, letting known addresses through, would let a distributed guesser through as well.
- Counters live in memory: a restart clears them, which needs access to the machine anyway.
- Every login, failed login, setup, password change and reset is written to the log with time and client address, never with the password.
- The login answer is the same for a wrong username and a wrong password, and takes the same time (a dummy hash is verified when the username is wrong).

#### 11.2.4 Change and reset the password

- **Settings → Account:** change the username or password (the current password is required), see active sessions (created, last seen, browser, address) and end any of them. A password change ends every other session.
- **Forgotten password:** `tether admin reset-password` on the machine (or `docker exec <container> tether admin reset-password`). The CLI runs in-process with the user's file permissions on `~/.tether`, so being able to run it already proves control of the data. It asks for a new password (or prints a random one with `--generate`), ends every session and logs the reset.
- `tether admin show` prints the username and when the password last changed.

#### 11.2.5 Data

```sql
-- history.db, migration 0002_auth.sql
CREATE TABLE admin (
  id INTEGER PRIMARY KEY CHECK (id = 1),          -- at most one row: single admin
  username TEXT NOT NULL,
  password_hash TEXT NOT NULL,                    -- Argon2id encoded hash
  created_at TEXT NOT NULL,
  password_changed_at TEXT NOT NULL
);
CREATE TABLE auth_sessions (
  id_hash TEXT PRIMARY KEY,                       -- sha256 of the cookie value
  created_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,                       -- created_at + absolute lifetime
  user_agent TEXT, client_addr TEXT
);
```

The admin lives in `history.db` because it must survive like the journal does: `index.db` is a disposable cache. Expired sessions are deleted at start-up and once an hour.

#### 11.2.6 Request checks

These apply to every request, signed in or not:

1. **Host allow-list.** Middleware rejects any request whose `Host` is not `127.0.0.1:<port>`, `localhost:<port>` or a host in `[server] allowed_hosts` (DNS-rebinding defence).
2. **Origin check.** Any request that changes state (`POST`, `PUT`, `PATCH`, `DELETE`), including login and setup, must carry an `Origin` equal to the app's own origin, if it carries one (NFR-SEC-03). Browsers always send `Origin` on these methods, so a hostile page can't leave it out; requests without it come from non-browser clients such as `curl`. With the `SameSite=Strict` cookie this blocks cross-site requests.
3. **Proxies.** Behind a reverse proxy, `X-Forwarded-For` and `X-Forwarded-Proto` are trusted only from addresses in `[server] trusted_proxies`. They decide the client address for rate limits and whether the cookie is `Secure`.
4. **Read-only mode.** In `--read-only` mode every plan and apply route returns `403 READ_ONLY_MODE`.

**Scripts and the CLI.** The CLI calls the service layer in-process (section 12) and needs no HTTP authentication. Scripts that call the HTTP API sign in through `/api/auth/login` and keep the cookie. Named API tokens for scripts are a later addition (section 21.2).

### 11.3 Endpoints

| Method      | Path                                                | Purpose                                                                                                                                                                     |
| ----------- | --------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET         | `/api/auth/status`                                  | `{setup_required, authenticated, username}`; no sign-in needed                                                                                                              |
| POST        | `/api/auth/setup`                                   | Create the admin from a username and a password; `409` once done                                                                                                              |
| POST        | `/api/auth/login`, `/api/auth/logout`               | Sign in (sets the session cookie); sign out                                                                                                                                 |
| GET, PATCH  | `/api/auth/account`                                 | Admin username and password-change time; change username or password (current password required)                                                                            |
| GET, DELETE | `/api/auth/sessions`, `/api/auth/sessions/{id}`     | Active sessions; end one, or all with `DELETE /api/auth/sessions`                                                                                                           |
| GET         | `/api/system/status`                                | Version, adapters, agent versions, writable flags, warnings, index state                                                                                                    |
| POST        | `/api/system/index/rebuild`                         | Empty the search index and read every session again, in the background (section 7.3)                                                                                        |
| GET         | `/api/sessions`                                     | Filter, sort and page sessions (cursor paging, 100 per page); without those archived in their agent unless `archived=true`                                                                                                                |
| GET         | `/api/sessions/facets`                              | The values each filter can take (the 50 commonest per filter), with counts over the sessions that are not archived. It takes the filters of `/api/sessions`, and counts each filter over what the others leave, not over itself; `newest` and `shared` do the same for the period and "Shared with me" |
| GET         | `/api/sessions/in-use`                              | The keys of the sessions whose file changed in the last 20 seconds                                                                                                                                                  |
| GET         | `/api/sessions/{key}`                               | Session metadata and summary                                                                                                                                                |
| GET         | `/api/sessions/{key}/messages`                      | Active-path messages in pages of 200, with `around=<message_id>`                                                                                                            |
| GET         | `/api/sessions/{key}/export`                        | Markdown or UIR JSON download                                                                                                                                               |
| POST | `/api/sessions/export` | R3. A zip with several sessions, as Markdown or UIR |
| POST | `/api/sessions/{key}/handoff` | R3. The brief as text, to read and edit before a plan is built; nothing is written |
| POST | `/api/sessions/{key}/handoff/model/check` | R3. What would be sent to the model and where, with a fingerprint; nothing is sent |
| POST | `/api/sessions/{key}/handoff/model` | R3. Send exactly that, once, and answer with the brief. Refused in read-only mode |
| GET         | `/api/search`                                       | Full-text search with filters (section 7.4)                                                                                                                                 |
| GET         | `/api/search/filters`                               | What the filters `agent:`, `account:` and `project:` can be, each with its number of sessions (section 7.4)                                                                 |
| POST        | `/api/plans/{kind}`                                 | Build a plan: `delete`, `fork`, `prune`, `transfer`, `import`, `rename`, `account-copy`, `skill-copy`, `skill-delete`, `mcp-copy`, `mcp-edit`, `mcp-delete`, `account-move`; in R3 also `handoff`, `skill-sync`, `mcp-sync` and `history-share`. `delete` takes several sessions in R3 |
| GET         | `/api/sessions/{key}/share/check`                   | What the share dialog shows first: the name, the repository, the pictures                                                                                                   |
| POST        | `/api/sessions/{key}/share/find`                    | Count each text the sharer wants hidden (FR-SHR-07); the answer does not repeat them                                                                                        |
| POST        | `/api/sessions/{key}/share`                         | Build and stream a `.tether` package (options: name, note, hidden hits)                                                                                                     |
| POST        | `/api/packages`                                     | Upload and open a package; returns the manifest                                                                                                                             |
| GET         | `/api/packages/{id}`, `/api/packages/{id}/messages` | One opened package; its messages for the viewer                                                                                                                             |
| GET         | `/api/plans/{id}`                                   | The plan's actions, previews, diffs, `warnings` (points to consider) and `cautions`                                                                                         |
| POST        | `/api/plans/{id}/apply`                             | Run the plan; returns `202` with a job id                                                                                                                                   |
| POST | `/api/batches/{kind}` | R3. Plan `transfer` or `handoff` for each of `sessions` (section 8.9); `202` with a job whose result has the `batch_id` |
| GET | `/api/batches/{id}` | R3. What each session's plan says and, once applied, how each one went |
| POST | `/api/batches/{id}/apply`, `/api/batches/{id}/undo` | R3. Run the plans one after the other as one job; take all of them back |
| GET         | `/api/operations`                                   | History, including trash (deletes still restorable)                                                                                                                         |
| POST        | `/api/operations/{id}/undo`                         | Build and run the undo plan                                                                                                                                                 |
| GET         | `/api/skills`, `/api/skills/{key}`                  | Matrix and one skill with its file tree                                                                                                                                     |
| GET         | `/api/mcp`, `/api/mcp/{key}`                        | Matrix and one server, secrets masked                                                                                                                                       |
| POST        | `/api/mcp/reveal`, `/api/mcp/{key}/check`           | Reveal one secret; health check (later, not in v0.3)                                                                                                                                             |
| GET, PUT, DELETE | `/api/sync`, `/api/sync/{kind}/{name}` | R3. Sync groups of skills or MCP servers with their drift; save or remove a group in `config.toml` |
| GET         | `/api/accounts`                                     | Profiles with accounts: title, e-mail and organization                                                                                                                                             |
| GET         | `/api/jobs/{id}`                                    | Job state and result                                                                                                                                                        |
| GET         | `/api/events`                                       | Server-Sent Events: `index.changed`, `job.progress`, `job.done`, `warning`                                                                                                  |

### 11.4 Jobs

- An in-process `JobRunner` with a write queue of size 1 (writes never run in parallel) and a read pool of 4 workers (index scans, exports, health checks).
- A job has `id`, `kind`, `status` (`queued`, `running`, `done`, `failed`), `progress` (0 to 1), `message` and `result`.
- Jobs are held in memory. Write results are also stored in the journal, so they survive a restart.

### 11.5 Errors

Errors use RFC 9457 `application/problem+json` with a stable `code`:

| Code               | HTTP | Meaning                                                             |
| ------------------ | ---- | ------------------------------------------------------------------- |
| `LIVE_TARGET`      | 409  | The agent is using a file the plan touches                          |
| `HASH_CONFLICT`    | 409  | A file changed between plan and apply                               |
| `PLAN_EXPIRED`     | 410  | Plan is older than 10 minutes; build it again                       |
| `UNSUPPORTED`      | 422  | The adapter lacks the capability, or the transport is not supported |
| `READ_ONLY_MODE`   | 403  | Server started with `--read-only`                                   |
| `WRITES_DISABLED`  | 403  | Writes are switched off (`TETHER_ENABLE_WRITES=0`)                  |
| `PATH_NOT_ALLOWED` | 403  | The plan touches a file outside the agents' folders and the data folder |
| `NOT_WRITABLE`     | 403  | A folder the plan writes in is read-only (a mount without write access), found before anything is written |
| `NO_SPACE`         | 507  | The disk of the data folder has no room for the snapshot, found before anything is written |
| `WRITE_LOCK_BUSY`  | 409  | Another change is being written (the server's or the CLI's)         |
| `VERIFY_FAILED`    | 500  | Write rolled back after the verify step                             |

## 12. CLI design

The CLI is a Typer app that calls the service layer in-process, so it works with or without a running server. Writes take the same global write lock as the server, so the two never write at once.

### 12.1 Commands

| Command                                                                           | Purpose                                                                                           | Release           |
| --------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | ----------------- |
| `tether` / `tether serve`                                                         | Start the server and open the browser. Options: `--host`, `--port`, `--no-browser`, `--read-only` | R1                |
| `tether init`                                                                     | Find agents and profiles, print a summary with the name and e-mail of each account               | R1                |
| `tether doctor`                                                                   | Agent versions, paths, writable flags, watcher status, unverified formats                         | R1                |
| `tether index rebuild`                                                            | Delete and rebuild `index.db`                                                                     | R1                |
| `tether list`                                                                     | Sessions with filters `--agent`, `--account`, `--project`, `--since`; `--archived` adds the archived ones                              | R1                |
| `tether search <query>`                                                           | Full-text search with the same filter syntax as the UI                                            | R1                |
| `tether show <key>` / `export <key> --format md\|uir`                             | Print or export a session                                                                         | R1                |
| `tether skills list\|show\|copy\|delete\|sync`                                    | Skills module                                                                                     | R1 read, R2 write, R3 sync |
| `tether mcp list\|show\|copy\|edit\|delete\|sync`                                | MCP module                                                                                        | R1 read, R2 write, R3 sync |
| `tether accounts list\|move`                                                       | Accounts module                                                                                   | R1 read, R2 move  |
| `tether fork\|prune\|delete\|rename <key>`                                        | Session writes                                                                                    | R2                |
| `tether transfer <key> --to <agent>[:profile] [--mode raw\|handoff] [--cwd PATH]` | Transfer                                                                                          | R2                |
| `tether handoff <key> [--to <agent>[:profile]] [--file] [--print] [--model [--hide TEXT]]` | Short brief instead of the whole session: a new session, `HANDOFF.md`, or the text | R3 |
| `tether fork <key> --cwd PATH` | Copy a session into another project folder | R3 |
| `tether delete\|transfer\|handoff\|export <key>…` | Several sessions at once | R3 |
| `tether accounts share-history` | One shared history for several Claude Code profiles | R3 |
| `tether share <key> [-o FILE] [--by NAME] [--note TEXT] [--hide TEXT]… [--hide-from FILE] [--yes]` | Write a `.tether` package; with text to hide, show the counts and ask first                       | R2                |
| `tether import <file> [--to <agent>[:profile]] [--cwd PATH]`                      | Show a package's manifest and repo match, then add it to an agent                                 | R2                |
| `tether history` / `undo <op-id>`                                                 | Operation history and undo                                                                        | R2                |
| `tether gc`                                                                       | Apply snapshot retention now                                                                      | R2                |
| `tether admin show\|reset-password [--generate]`                                  | Show the admin; reset a forgotten password and end every session (section 11.2.4)                 | R1                |
| `tether dev scrub\|new-adapter`                                                   | Contributor tools: anonymise fixtures; scaffold an adapter                                        | R1                |

### 12.2 Conventions

- `--json` prints machine-readable output on every command. Human output uses `rich` tables.
- Every write prints the plan and asks for confirmation. `--yes` skips the question; `--dry-run` prints the plan and stops.
- Session keys can be shortened to any unique prefix of 6 or more characters.
- Exit codes: `0` success, `1` error, `2` usage error, `3` blocked by a guard (live, read-only), `4` conflict (hash changed, name clash).

## 13. Frontend design

The web app is a React single-page app built with Vite and TypeScript. It holds almost no state of its own: server data lives in TanStack Query, and filters live in the URL. Every write goes through one shared pattern: plan, preview, apply, then undo from a toast.

### 13.1 Stack

| Concern        | Choice                                                                           | Reason                                                   |
| -------------- | -------------------------------------------------------------------------------- | -------------------------------------------------------- |
| Framework      | React 19, TypeScript (strict), Vite                                              | Large contributor pool; fast builds                      |
| Routing        | TanStack Router                                                                  | Type-safe routes and typed URL search params for filters |
| Server state   | TanStack Query                                                                   | Caching, invalidation from SSE events, retries           |
| API client     | `openapi-typescript` + `openapi-fetch`, generated from the backend's OpenAPI     | Types always match the backend                           |
| UI kit         | shadcn/ui (Radix primitives + Tailwind CSS)                                      | Accessible components kept in the repo                   |
| Long lists     | TanStack Virtual                                                                 | 10,000-row tables and long transcripts (NFR-PERF-03)     |
| Tables         | TanStack Table                                                                   | Sorting, column choice, row selection                    |
| Code and diffs | CodeMirror 6 with its merge view; Shiki for read-only highlighting (lazy-loaded) | Lighter than Monaco                                      |
| Markdown       | `react-markdown` + `remark-gfm`                                                  | Message and `SKILL.md` rendering                         |
| Forms          | `react-hook-form` + `zod`                                                        | MCP form editing                                         |
| Icons          | `lucide-react`                                                                   |                                                          |
| Tests          | Vitest + Testing Library; Playwright end-to-end                                  |                                                          |

### 13.2 Screens and routes

| Route                      | Screen            | Main parts                                                                                                                                                       |
| -------------------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`                        | Sessions          | Facet panel (agent, account, project, date, model, shared with me); virtualised table; bulk-select bar; Import button; drop a `.tether` file anywhere to open it |
| `/sessions/$key`           | Session viewer    | Header (title, agent, account, path, tokens, "Shared by" label); action bar (Resume, Export, Share, Prune, Fork, Transfer, Delete); virtualised message timeline |
| `/packages/$id`            | Shared session    | Who shared it and when, source agent, repository match and commit state, target agent and folder, plan preview; "Read first" opens the viewer                    |
| `/search?q=`               | Search            | Results grouped by session with highlighted snippets; suggestions for the filters under the box                                                                  |
| `/skills`, `/skills/$name` | Skills (beta)     | Matrix of skills by places (Installed, Differs, Not installed; a dashed Add pill); a skill opens as a page of its own, like a session, with its `SKILL.md`, its files and links to the other places it is in. Read-only: every button that changes something is disabled |
| `/mcp`, `/mcp/$name`       | MCP servers (beta) | Matrix (Set up, Different settings, Not set up); the picked server opens in a panel beside it with Form and JSON tabs and masked secrets with Reveal. Read-only, like Skills |
| `/accounts`                | Accounts          | Profiles grouped by agent, one row each: the account's name (or Account1...), its e-mail and organization, folder, session count, "Changes allowed" or "Read only for now"               |
| `/history`                 | History and trash | Tabs All changes and Deleted items; a read-only table of operations (When, Change, Where, Result), with no undo or restore       |
| `/settings`                | Settings          | Profiles and paths, retention, handoff provider; **Appearance** tab: theme (Light, Dark or System); **Account** tab: username, password change, active sessions, sign out everywhere                         |
| `/setup`                   | Create admin      | Shown only while no admin exists: username, password twice, strength meter                                                 |
| `/login`                   | Sign in           | Username and password; shows the wait time after too many failures                                                                                               |
| `/welcome`                 | First run         | Own full-window page: agents and sessions found, warnings, the accounts found (name, e-mail, organization), "Open my sessions"                                                      |

The app shell has a dark left navigation rail and an alert area for adapter warnings. A button in the rail hides it, leaving a narrow strip with the button that brings it back; the choice is kept in the browser. The sessions list has the top bar with the global search bar (a button that opens the command palette), the read-only badge and the account menu (username, Settings, sign out); the other screens start with their own header, as their boards do, and `Ctrl/⌘ K` opens a command palette from anywhere, which also suggests the values of a search filter, goes to Settings and signs out. `/setup`, `/login` and `/welcome` are full-window screens outside the shell, on the first-run board's ink page.

### 13.3 Session viewer

- Messages render on the active path. User and assistant text is Markdown. Tool calls show as one collapsed line (tool name and a short input summary) that expands to input and output. Thinking blocks are collapsed and marked read-only. Forked branches show as a "2 other branches" marker.
- **Prune mode** adds a checkbox to each message and tool output. A sticky bar shows estimated tokens before and after, and pairing errors from `uir.validate()` inline. "Save as fork" builds a `fork` plan.
- **Transfer** opens a four-step dialog: target agent and profile; mode (raw or handoff); options (working directory, thinking); preview of the plan and the dropped items. The result step shows the resume command with a copy button.
- **Share** opens a dialog: the name shown to the receiver, an optional note, the text to hide (one on each line) and the repository line. With no text to hide, "Save the file" downloads the package. With some, "Find this text" shows how often each was found, and "Proceed" downloads it.
- Deep links: `/sessions/$key?m=<message_id>` scrolls to and highlights a message.

### 13.4 Shared write pattern

1. An action calls `POST /api/plans/{kind}`.
2. `PlanPreviewDialog` shows the title, each file action with its diff (CodeMirror merge view) and one section, "Points to consider": the plan's `cautions` first (a live agent that may write over the change, a change that is blocked), then its `warnings`, as one neutral list. More than a few plain points are folded into a `<details>`; cautions never are. Destructive actions need a typed confirmation when they touch more than 10 files.
3. "Apply" calls `/apply`, then follows the job over SSE with a progress bar.
4. On success, a toast offers "Undo" for 5 seconds. After that the app offers no undo: History only shows the journal. The snapshot is still kept (section 8.7), so `tether undo` works from the CLI.
5. On a `409`, the dialog explains the cause (agent running, file changed) and offers "Rebuild plan".

### 13.5 Data flow and live updates

- One `EventSource` on `/api/events` per tab. `index.changed` invalidates the affected session and list queries. `job.*` events update the job store.
- Filters, sort order and the selected session live in URL search params, so views can be bookmarked and shared.
- Small UI preferences (theme, column choice, density) are kept in `localStorage`, wrapped in `try/catch`.

### 13.6 Look and accessibility

- **Two themes.** The light theme has a dark side rail and is what the boards draw (D1). The dark theme changes only the colour tokens, in one block of `web/src/styles.css`; a test checks that text in both themes has a contrast of at least 4.5 to 1. The app follows the system, also when it changes while the page is open, unless Light or Dark is chosen in the account menu or in Settings, **Appearance**. Both draw the choice as a row of three icons (Light, Dark, System), named on hover and for screen readers. The choice is kept in the browser, and `web/public/theme.js` applies it before the page is drawn. `ink` is the text colour and changes with the theme; what is dark in both themes uses `night`.
- **The boards.** The screens are drawn to the boards of `docs/design/ui-design.html`, which are 1440 px wide at 100% zoom, so type and space are in pixels, not rem.
    - **Fonts.** IBM Plex Sans, Sans Condensed (titles) and Mono (code, paths, names of skills and servers), bundled in the web app and served from it. The app makes no request to any other site, so there are no web-font links.
    - **Tokens.** Colours, type roles, radii (6, 8, 10, 12, 14 px) and sizes are CSS variables in `web/src/styles.css` under the names the design system uses (`ink`, `page`, `surface`, `line`, `quiet`, `focus`, `match`, the success, caution and danger pairs). There are no shadows.
    - **Parity check.** `pnpm --dir web test:parity` (Playwright, Chrome) renders each board and the same screen of the app with the same demo data and a fixed clock, and fails when more than a set share of pixels differ. Each screen has its own budget (`web/e2e/parity.spec.ts`); the difference that remains is what this release does not build (prune mode, the copy preview, the history rows).
    - **Release 2 controls.** A control the boards draw for a later release (Import, Share, Fork, Delete, Add server, Copy skills, Undo, Restore, the select boxes) is shown disabled with the tip "Comes in release 2", so the screen keeps the layout of its board.
- **Logo.** One cord between two nodes: a session moving from one agent to another. The files are in `docs/design/brand/logo/` (usage rules in its README): `svg/tether-mark.svg` for light backgrounds, `svg/tether-mark-on-dark.svg` for the side rail and dark panels, the app icon, favicon, lockups and PNG sizes. The nodes use the blue-to-mint gradient (`#4F7DF3` to `#35D0C0`). The wordmark "tether.ai" is drawn as monoline strokes in the lockups, so no font is needed. The previous logo is kept in `docs/design/brand/legacy/`.
- **Agent logos.** Each agent shows its own mark next to its name, never alone and never as the only cue. The files are in `docs/design/brand/`: `Claude_Symbol_0.svg` (Claude Code and Claude Desktop), `OpenAI_Symbol_*.svg` (Codex), `Cursor_Symbol_*.svg`, `OpenCode_Symbol_0.svg`, `Google_Antigravity_Symbol_0.svg` (also used for Antigravity CLI) and `GitHub_Copilot_Symbol_*.svg` (Copilot CLI, including the GitHub Copilot app, and Copilot). For Codex, Cursor and Copilot, the `_0` files are white (for the dark side rail) and the `_dark` files are dark (for light backgrounds). Sizes: 16 px inline (lists, tables, matrix headers, filters), 20 px in section headings, and a white rounded tile for 38 px and above. The web app copies these files into `web/src/assets/agents/` under stable names (`claude.svg`, `codex.svg`, `codex-on-dark.svg`, and so on) and keeps them out of any colour-coded legend. The logos are trademarks of their owners and are used only to identify each agent.
- Each agent has a fixed colour and icon, used the same way in every table and matrix.
- Every action is reachable by keyboard; dialogs trap focus; colour is never the only signal (matrix cells also use icons). Contrast meets WCAG 2.1 AA (NFR-A11Y-01), checked with `axe` in the Playwright suite. The Vitest suite also runs `axe` on every screen and on the open dialogs and menus, with the contrast rule off because jsdom has no layout, and tests that every screen can be reached and every dialog kept in with the keyboard alone.

## 14. Configuration, data folder and logging

All of Tether.ai's own state lives in one folder, `~/.tether/`, or `$TETHER_HOME` when set (ADR-7). Settings come from `pydantic-settings` with this precedence: CLI flags, then `TETHER_*` environment variables, then `config.toml`, then defaults.

### 14.1 Data folder

```text
~/.tether/                 # mode 0700
├── config.toml                 # user settings (written by init and the Settings screen)
├── index.db                    # disposable cache (section 7)
├── history.db                  # journal of operations; never auto-deleted
├── snapshots/<op-id>/          # manifest.json + files/ (section 8)
├── plans/                      # pending plans, expire after 10 minutes
├── inbox/<package-id>/         # opened .tether packages (section 9.5)
├── run/                        # server.pid, write.lock
└── logs/tether.log        # rotating, 5 files × 10 MB
```

**One kernel at a time.** SQLite's locks and shared memory belong to the system kernel. Docker Desktop on macOS and Windows runs containers in a virtual machine, so a copy started with `uvx` and one in Docker do not see each other's locks on a shared `~/.tether`, and damage the databases. Each server therefore keeps `run/server-<kernel>.json` and writes it again every 2 seconds (`infra/presence.py`). A server or command on another kernel that sees the file change refuses to start and names the other copy; a file that does not change for 7 seconds was left by a crash and is deleted. Clocks are not compared. Two copies on one kernel (a command next to the server, a container on Linux) are allowed: there the locks work.

### 14.2 `config.toml`

```toml
[server]
host = "127.0.0.1"
port = 8765
open_browser = true
allowed_hosts = []               # extra Host values, e.g. "tether.home.lan"
trusted_proxies = []             # reverse proxies whose X-Forwarded-* headers are trusted

[auth]                            # the admin itself lives in history.db, never here
idle_timeout_hours = 12
session_max_days = 30

[[profiles]]                      # extra profile folders
agent = "claude"
path = "~/.claude-work"

[adapters.cursor]
enabled = false

[index]
tool_output_max_chars = 4000
exclude_projects = ["~/scratch/*"]

[safety]
retention_days = 30
retention_gb = 2
live_window_seconds = 10

[handoff]
summariser = "rules"              # or "model": offers a summary by the model below, next to the rules
provider = "anthropic"            # anthropic | openai-compatible
model = ""                        # empty: the default for Anthropic; needed for the other
api_key_env = ""                  # the NAME of the variable with the key; the key itself is never stored
                                  # empty: ANTHROPIC_API_KEY for Anthropic, no key for the other
base_url = ""                     # e.g. "http://localhost:11434/v1" for a local model
max_input_chars = 300000          # lower it for a model with a small context window
timeout_seconds = 180

[sharing]
display_name = ""                 # empty: use git config user.name
project_roots = ["~/code"]        # extra places to look for local clones
max_package_mb = 500

[[sync.skills]]                   # R3
name = "core"
skills = ["frontend-design", "code-review"]
profiles = ["claude:~/.claude", "codex:~/.codex"]
source = "claude:~/.claude"

[[sync.mcp]]                      # R3
name = "databases"
servers = ["postgres"]
profiles = ["claude:~/.claude", "codex:~/.codex"]
source = "claude:~/.claude"
```

### 14.3 Logging

- `structlog`, with JSON lines in the log file and readable lines on the console. `--log-level` and `TETHER_LOG_LEVEL` set the level; the default is `INFO`.
- A redaction processor removes any field named like a secret, and any value longer than 200 characters, before writing. Message text is never logged (NFR-PRIV-01).
- Each request and each operation gets an id that appears in every log line it causes.
- `tether doctor --bundle` writes a zip of logs, `doctor` output and the redacted config, for bug reports. It contains no session content.

## 15. Security and privacy design

Tether.ai reads private code conversations and MCP secrets, and it can rewrite agent configs. The main threats are a web page attacking the localhost server, other users on the same machine, and leaks through snapshots, logs or exports.

| Threat                                                                      | Control                                                                                                                                                                                      |
| --------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A malicious web page sends requests to `localhost:8765` (CSRF)              | `SameSite=Strict` session cookie; `Origin` check on every state-changing request, login included                                                                                             |
| Someone guesses the admin password                                          | Argon2id hash; 12-character minimum and a common-password list; per-address and global login back-off; same answer and timing for wrong username or password; every attempt logged           |
| Someone reaches the port before the admin exists and claims the instance    | Listens on 127.0.0.1 only by default; Host and Origin checks; a warning when listening elsewhere; unattended setup. Someone on the same machine could still be first: accepted (11.2.1), undone with `tether admin reset-password`                                                                                              |
| A session cookie is stolen                                                  | `HttpOnly`, `Secure` over HTTPS, 12-hour idle and 30-day absolute expiry; sessions listed and revocable in Settings; a password change ends all other sessions                               |
| A copy of `history.db` leaks                                                | It holds only the password hash and SHA-256 hashes of session ids, which can't be used to sign in                                                                                            |
| The admin forgets the password                                              | `tether admin reset-password`, which needs shell access to the machine or container that owns the data folder                                                                                |
| DNS rebinding makes a hostile domain resolve to 127.0.0.1                   | `Host` allow-list middleware                                                                                                                                                                 |
| Another user on the machine reads data                                      | Server binds to 127.0.0.1; the admin login is required even there; data folder 0700, files 0600                                                                                              |
| Exposure on a network (Docker, homelab)                                     | The admin login protects every route; non-local binding needs an explicit `--host` and prints a warning; TLS is left to a reverse proxy (`trusted_proxies`), with a documented Caddy example |
| Agent credentials leak                                                      | Adapters may read an agent's login and config files to learn who is signed in and keep only the non-secret account fields. The paths that copy files (snapshots, the journal, exports, shared packages) keep a denylist (for example `~/.codex/auth.json`, `~/.claude/.credentials.json`), so a token cannot leave through them (FR-SAFE-09)                                 |
| MCP secrets leak through the UI                                             | Masked by default; reveal is a separate, logged action without the value (FR-MCP-03)                                                                                                         |
| Secrets in snapshots                                                        | Snapshots of config files necessarily hold MCP env values. They stay in the 0700 data folder, are covered by retention, and are never included in `doctor --bundle`                          |
| Session content sent to a model provider                                    | Only in handoff with `summariser = "model"`; the user confirms each send and sees the size and destination; the key comes from an environment variable                                       |
| A shared package carries more than the sender meant (tokens in tool output) | Packages are shared between people who trust each other, so the controls are light: the sender types what must not be in it and sees how often it was found, the dialog says that nothing else is hidden, and remote URLs are stripped of credentials |
| A received package is malformed                                             | The archive check in section 9.5 (size cap, entry paths, no symlinks, hashes); the session opens read-only before it is added to any agent, and adding it is an undoable write               |
| Path traversal in plans (for example a skill named `../../`)                | The engine resolves every path and refuses anything outside the profile roots, the project folders in the plan, and the data folder                                                          |
| Malicious third-party adapter                                               | Adapters are code the user installs; `doctor` lists them with their package source. Core adapters ship in the main package                                                                   |
| Supply chain                                                                | Locked dependencies (`uv.lock`, `pnpm-lock.yaml`); Dependabot; `pip-audit` and `pnpm audit` in CI; PyPI trusted publishing; Sigstore attestations on releases                                |

- **No telemetry.** Tether.ai makes no network calls except the handoff model calls a person starts and confirms.
- **Content Security Policy.** The SPA is served with `default-src 'self'`, no inline scripts, and `frame-ancestors 'none'`. Rendered Markdown is sanitised; raw HTML in messages is shown as text.

## 16. Performance design

Each SRS performance target maps to a specific technique and a benchmark that runs nightly on a synthetic history of 10,000 sessions (about 2 GB) made by `tests/perf/generate.py`.

| Target                                                          | Technique                                                                                                                                            | Benchmark                              |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| First index of 10,000 sessions in under 2 minutes (NFR-PERF-01) | `orjson` parsing; a process pool; batched inserts of 500 rows; capped tool text in FTS                                                               | `bench_first_index`                    |
| Incremental update in under 5 seconds                           | Fingerprints from `stat()` only; watcher-targeted rescans; skills and MCP scans stay small                                                           | `bench_incremental` (touch 20 files)   |
| Search in under 500 ms (NFR-PERF-02)                            | FTS5 with `bm25`; filters on indexed columns; at most 50 sessions × 3 hits per page                                                                  | `bench_search` (20 query shapes, p95)  |
| A 50 MB transcript opens in under 3 seconds (NFR-PERF-03)       | The server parses once and caches up to 5 UIR sessions (LRU, 500 MB cap); pages of 200 messages; virtualised rendering; tool output loaded on expand | `bench_open_large` + Playwright timing |
| Start to first screen in under 30 seconds (NFR-USE-01)          | The UI opens at once from the existing index; the scan runs in the background with progress                                                          | `bench_cold_start`                     |

Other measures:

- Responses over 1 KB are compressed (GZip middleware). Static assets have hashed names and long cache lifetimes.
- Large exports stream to the client instead of being built in memory.
- Memory budget: under 300 MB resident for the 10,000-session benchmark, excluding the UIR cache.
- A benchmark that is more than 20% slower than the last release fails the nightly job.

## 17. Testing strategy

The riskiest code is the code that writes agent files, so most test effort goes there: contract tests per adapter, property tests on the writers, and fault injection on the engine. Everything runs against a fake home folder built from the fixture kit, never the developer's real one.

### 17.1 Test layers

| Layer                    | Tool                                                        | What it covers                                                                                                                                                                             | Runs                              |
| ------------------------ | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------- |
| Unit                     | pytest                                                      | Domain models, UIR validation, normaliser, tool maps, masking, search query parser                                                                                                         | Every PR                          |
| Adapter contract         | pytest suite in `adapters.sdk.contract`                     | For every fixture: detect, list, read; unmodified write is byte-identical; write then read gives the same UIR; plans touch only allowed paths                                              | Every PR, per adapter             |
| Property-based           | Hypothesis                                                  | UIR round trips; JSON and TOML writers keep every non-MCP key and comment; path remap never changes non-path strings; package write then read gives the same UIR; remote URL normalisation | Every PR                          |
| Engine fault injection   | pytest + `TETHER_FAULT` hook                                | A simulated crash after each step and after each action; the result is either fully applied or fully restored (AC-10)                                                                      | Every PR                          |
| API                      | pytest + HTTPX `AsyncClient`                                | Setup, login, back-off, session expiry and revocation, password reset; Host and Origin checks; plan and apply flow; error codes                                                       | Every PR                          |
| Frontend unit            | Vitest + Testing Library                                    | Components, hooks, URL filter parsing                                                                                                                                                      | Every PR                          |
| End-to-end               | Playwright + `axe`                                          | AC-1 to AC-10, AC-13 and AC-14 flows against a server on the fixture home (two fixture homes for sharing); accessibility checks                                                            | Every PR (Linux), nightly (macOS) |
| Performance              | pytest-benchmark                                            | Section 16                                                                                                                                                                                 | Nightly                           |
| Real agents              | Docker job with current Claude Code and Codex CLI installed | Version detection; format checks on freshly created files where no login is needed                                                                                                         | Nightly                           |
| Manual release checklist | Maintainer machine with logged-in agents                    | Resume works after transfer, fork and account move (AC-6 to AC-8)                                                                                                                          | Each release                      |

### 17.2 Fixture kit

- `tests/fixtures/<agent>/<agent-version>/` holds real session files, skills and configs, plus an `expected/` folder with the UIR and metadata each should produce.
- `tether dev scrub <path>` anonymises a real folder before it is committed: it replaces text with lorem text of the same length and structure, hashes ids consistently, swaps emails and paths, and drops secrets.
- A new agent version is supported by adding its fixture folder and its version to the adapter's `tested_versions`, in one pull request.
- `tests/conftest.py` builds a temporary home folder from fixtures for every test and sets `HOME`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME` and `TETHER_HOME` to point into it.

### 17.3 Quality gates

- Coverage at least 80% for `domain`, `engine`, `index`, `services` and `transfer` (NFR-MAINT-02).
- `ruff` (lint and format), `mypy --strict` for the package, `import-linter` rules (section 3), `eslint` and `tsc --noEmit` for the web app.
- A pull request that changes an adapter's write path must add or update a contract fixture.

## 18. Build, CI/CD and release

The build ships one artefact for end users: a Python wheel that already contains the compiled web app. The Docker image is built from that wheel. Releases are cut from tags by GitHub Actions; nobody publishes from a laptop.

### 18.1 Build

1. `pnpm --dir web install --frozen-lockfile && pnpm --dir web build` writes the SPA to `src/tether/web/dist/`.
2. `uv build` makes the wheel and sdist with `hatchling`. A build hook fails the build if `web/dist/index.html` is missing, so a wheel can never ship without its UI.
3. Developers run the app in containers, with no Python or Node on the host. `make dev` starts `docker/compose.dev.yaml`: an `api` service running `tether serve --reload --no-browser` on port 8765 and a `web` service running Vite on port 5173 with a proxy to the API. The codebase is bind-mounted, so code changes reload the running app; dependencies live in named volumes. Tests, lint and builds run in a one-off `tools` service. The host's home folder is mounted read-only at `/host-home` for checks against real agent data.

### 18.2 Workflows

| Workflow      | Trigger                                           | Jobs                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `ci.yml`      | Every pull request and push to `dev` or `main`    | Lint and type checks; Python tests on Ubuntu × Python 3.11, 3.12, 3.13 (required) and on macOS × 3.12 (informational: it reports but cannot hold a merge); web unit tests; Playwright on Ubuntu; build the wheel and smoke-test `uvx --from dist/*.whl tether doctor`                                                                                                                                                                |
| `nightly.yml` | Daily at 02:00 UTC                                | Performance benchmarks; Playwright on macOS; real-agent job; `pip-audit` and `pnpm audit`                                                                                                                                                                                                                                                                                                                                            |
| `release.yml` | Push to `main` (release-please)                   | Keep the release PR up to date (`pyproject.toml`, `CHANGELOG.md` and the `tether-hub` entry in `uv.lock`). When it is merged: tag `vX.Y.Z` and GitHub release with notes, then dispatch `publish.yml` on `main` for that tag                                                                                                                                                                                          |
| `publish.yml` | Dispatched by `release.yml`; manual (dry run)     | Check the tag (`vX.Y.Z`, matches `pyproject.toml` and `uv.lock`, commit on `main`); build the web app and wheel and smoke-test it; publish to PyPI through trusted publishing (waits for the maintainer); then build the image for `linux/amd64` and `linux/arm64`, smoke-test it, push it to GHCR with a Sigstore attestation                                                                                                       |
| `docs.yml`    | Pull requests, pushes to `main` and manual runs; the first two only for `site/` | The React website: PRs build it and run its tests and checks without publishing; a push to `main` that touches `site/`, or a manual run on `main`, publishes it to GitHub Pages (see `docs/engineering-handbook.md` section 11) |

`publish.yml` is a workflow of its own because PyPI refuses a reusable workflow as a trusted publisher, and `release.yml` starts it with `workflow_dispatch` because a release made with `GITHUB_TOKEN` starts no other workflow (`workflow_dispatch` is the exception). One release ships the package and the image at the same version, and nothing but the wheel is published for a version PyPI did not take. The website is not part of a release: `docs.yml` publishes it at each merge into `main` that touches `site/`.

### 18.3 Versioning and contribution flow

- Semantic versioning. Releases R1 to R4 map to `0.1`, `0.2`, `0.3` and `1.0`.
- Conventional Commits; `release-please` opens the release pull request and writes `CHANGELOG.md`.
- All work happens on `dev`, with no feature branches, one commit per task of the implementation map (`docs/project/implementation-map.md`). Each phase ends with one pull request from `dev` to `main`.
- `main` is protected: CI must pass, and pull requests are merged with **merge commits only** (no squash, no rebase), so every task commit is kept. The maintainer reviews and merges each pull request.
- Every commit is a Conventional Commit, checked by a `commit-msg` hook and by CI. Merge commits are not, so release-please counts only the task commits.
- `pre-commit` runs `ruff`, `prettier`, `eslint` and a secret scanner (`gitleaks`) before each commit.
- GitHub Issues are open for bug reports and ideas from users. The maintainers' own work is tracked in the implementation map, and tags and releases track what shipped. Requirement changes go through the `srs-change` process in SRS section 14.3.

## 19. Deployment and upgrades

There are three ways to run Tether.ai: `uvx` for a quick try, `pipx` or `uv tool` for daily use, and Docker for servers. All three use the same wheel and the same data folder layout.

### 19.1 Local install

| Method  | Command                                                   | Notes                                                                                                             |
| ------- | --------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Try it  | `uvx tether-hub`                                          | Cached environment; always the latest release                                                                     |
| Install | `uv tool install tether-hub` or `pipx install tether-hub` | Puts `tether` on the PATH                                                                                         |
| Upgrade | `uv tool upgrade tether-hub`                              | The app prints a notice when a newer release exists, only if the user turned on the update check (off by default) |

Only one server runs per data folder: `run/server.pid` plus a file lock. A second `tether` call opens the browser on the running server instead of starting another.

### 19.2 Upgrades and migrations

- **`index.db`:** a schema mismatch deletes and rebuilds it (section 7.1).
- **`history.db`:** numbered SQL files in `src/tether/infra/migrations/` (`0001_operations.sql`, ...), applied by `tether.infra.history_db`. At start-up the app copies `history.db` to `history.db.bak-<version>`, then applies the missing files in one transaction.
- **`config.toml`:** a `config_version` key; old keys are migrated in code and the file is rewritten with a backup.
- **Snapshots:** each manifest carries its format version, so undo works across upgrades. A snapshot that is too old to read is reported, never silently skipped.

### 19.3 Docker

The image is built from the released wheel, so it runs exactly what PyPI serves; its dependencies are installed at the versions of `uv.lock`. The build context is only the wheel, `pyproject.toml` and `uv.lock` (`docker/Dockerfile.dockerignore`).

```dockerfile
# docker/Dockerfile (abridged)
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
RUN --mount=type=bind,target=/ctx  # fails with a clear message unless exactly one dist/tether_hub-*.whl is there
    uv export --frozen --no-dev --no-emit-project -o /tmp/requirements.txt \
    && uv venv /opt/venv && uv pip install --require-hashes -r /tmp/requirements.txt \
    && uv pip install --no-deps /ctx/dist/tether_hub-*.whl

FROM python:3.12-slim-bookworm
COPY --from=build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH TETHER_HOME=/data TETHER_CONTAINER=1 HOME=/tmp
RUN mkdir -p /data && chmod 1777 /data
EXPOSE 8765
HEALTHCHECK CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=4)"]
ENTRYPOINT ["tether", "serve", "--host", "0.0.0.0", "--no-browser"]
```

- `make image` builds it as `tether-ai:dev`; `make image-test` runs `scripts/smoke_test_image.sh`: the image started as a user id that is not in its `/etc/passwd`, on the fixture home and then on an empty one.

- Compose file: `docker/compose.yaml` (SRS section 11.2). The container runs as the host user (`user: "${TETHER_UID}:${TETHER_GID}"`), the home folder is mounted read-only at `/host-home` (a single-file mount of `~/.claude.json` would keep showing the old file after Claude Code replaces it, so a login switch would go unseen; the cost is that the container can see all of the home folder, so the app must open only the agents' own paths, which `tests/test_home_access.py` checks), the agent folders are mounted again on top (writable; `TETHER_READ_ONLY=1` refuses every change), the data folder `~/.tether` is mounted at `/data`, and the host port is published on `127.0.0.1` only.
- With `TETHER_CONTAINER=1`, binding to `0.0.0.0` inside the container is allowed without the `--host` warning, because exposure is set by the port mapping. The admin login is still required. On first start the web app asks for the admin's username and password, or the admin is created unattended from `TETHER_ADMIN_USERNAME` and `TETHER_ADMIN_PASSWORD_FILE` (a Docker secret).
- `TETHER_HOME_MAP=/home/me=/host-home` makes the adapters read the agents' folders on the container side and shows every folder (profiles, session files, skills, MCP config files, the `CLAUDE_CONFIG_DIR` of a resume command) on the host side, so resume commands work on the host. Paths the agents recorded themselves, such as a session's working folder, are host paths already.
- The live guard cannot see host processes from inside a container. A change to a session is refused only when that session's transcript was just written, which a container can see; a session file or daemon pid file that may name a running agent is a warning, since it may be stale. Changes to settings, MCP servers and skills still treat any session file as a running agent. A change to a Claude Desktop account, whole or by session, goes ahead, since its process cannot be seen: the preview says that Claude Desktop could not be checked, to restart it to see the change (and, for settings and the like, to close it first, because it may write its own settings over the change), and adds a plain point that only file age and lock files were checked (ADR-16).
- `/api/health` needs no sign-in and returns only `ok` and the version.

## 20. Implementation plan

R1 is built in eight milestones, each ending in something that runs and is tested. The format spike (M2) comes before any adapter code, because every unverified path in the SRS is decided there. R2 starts with the engine, never with a feature that writes.

### 20.1 R1 — read-only hub (v0.1)

> **Scope decision (16 December 2026): v0.1 ships with the Claude adapter only** (Claude Code transcripts and Claude Desktop). The other five read adapters (Codex, Cursor and Cursor CLI, OpenCode, Antigravity, and Copilot CLI with the GitHub Copilot app) follow in 0.1.x releases, each as soon as its format report and fixtures exist. (Codex did, in 0.1.2. On 29 December 2026 Cursor, OpenCode and Antigravity moved to R3, and Copilot to later.) The milestones below keep their order; M2 and M3 are done for Claude and continue for the rest after the tag, and the acceptance tests of v0.1 run against the Claude fixture home.

1. **M0 Bootstrap.** Repo, `uv` project with `src/` layout, Vite app, `ruff`, `mypy`, `import-linter`, `pre-commit`, `ci.yml`, license, `CONTRIBUTING.md`, `dev` branch and rulesets.
    - Done when: CI is green on an empty app that serves a "hello" page from the wheel.
2. **M1 Core foundations.** Domain models, UIR models and schema export, settings and `config.toml`, data folder, logging with redaction, `history.db` migrations runner.
    - Done when: unit tests pass; `schemas/uir-1.0.json` is generated in CI.
3. **M2 Format spike.** On real installs of Claude Code, Claude Desktop, Codex (CLI and desktop app), Cursor, OpenCode and Antigravity: confirm paths, record types, Desktop pointer fields, Codex index behaviour and tool names. Build `dev scrub` and commit the first fixtures.
    - Done when: a short report in `docs/formats/` per agent, and fixtures with `expected/` outputs.
4. **M3 Read adapters.** Registry, version gating, SDK helpers, and the read side of the six adapters (sessions, skills, MCP, accounts). Antigravity may ship as metadata-only.
    - Done when: the contract suite's read tests pass for every fixture.
5. **M4 Index and search.** `index.db` schema, scanner with process pool, watcher, FTS search with filters.
    - Done when: `bench_first_index` and `bench_search` meet their targets.
6. **M5 API and CLI (read).** App factory, single-admin authentication (setup, login, sessions, back-off, `tether admin`), request checks, read endpoints, SSE events, jobs, CLI read commands, `init`, `doctor`, OpenAPI export.
    - Done when: API tests pass, including the security checks.
7. **M6 Web app (read).** Setup and sign-in screens, shell and navigation, Sessions list, Session viewer, Search, Skills matrix, MCP matrix, Accounts, Welcome, Settings (read-only parts), export.
    - Done when: Playwright runs AC-1 to AC-5 and AC-15 green.
8. **M7 Release v0.1.** Docs (quick start, FAQ, adapter guide draft), README with GIFs, `release.yml`, PyPI name reserved.
    - Done when: `uvx tether-hub` works on a clean Linux and macOS machine; tag `v0.1.0`.

### 20.2 R2 — safe writes (v0.2)

1. **Engine.** Executor, snapshots, journal, guards, recovery, retention, the `TETHER_FAULT` hook and the fault suite.
2. **Plans API and UI.** `/api/plans`, `PlanPreviewDialog`, History screen, undo.
3. **Session writes.** Delete and trash, rename, edit text, prune and fork.
4. **MCP and skills writes.** JSON and TOML surgical writers, copy, edit, delete; skills copy and delete.
5. **Accounts.** Move a Desktop session to another account.
6. **Transfer.** Normaliser and tool maps; Claude Code to Codex (native import first) and Codex to Claude Code.
7. **Sharing.** Package writer and reader, archive checks, repo matcher, hiding text, `shared_imports` table, share dialog and package screen. Done when AC-13 and AC-14 pass.
8. **Release.** AC-6 to AC-10, AC-13 and AC-14 pass, plus the manual resume checklist; tag `v0.2.0`.

### 20.3 R3 — the other agents, handoff and sync (v0.3)

The tasks are in the [v0.3 implementation map](implementation-map-v0-3.md). The scope was set on 29 December 2026: writes for Cursor, OpenCode and Antigravity, handoff, path remap, bulk actions, sync groups and the shared-history wizard. The skill editor (FR-SKL-08) and the MCP health check (FR-MCP-10) are left out for now.

**Where it starts from.** Reading Cursor, OpenCode and Antigravity was planned for R1 and never built, so R3 includes it. Path rewriting already works in transfers and shared sessions. The engine, the plans, the preview and undo are used as they are, with two additions (sections 8.2 and 5.7).

1. **Groundwork.** No list of two agents left in the code: a third adapter is offered wherever its capabilities allow it. Sessions in a shared database stamped by their rows, reading that leaves no file behind, snapshots without credentials. The maintainer makes the test sessions meanwhile.
    - Done when: a fake third agent, with its sessions in one database, passes the contract suite and appears in every screen.
2. **Path remap and handoff.** Both work for Claude and Codex at once and need no new agent. Handoff comes early because it is what remains for an agent that can't be written to.
    - Done when: a session forked into another folder, and one started from a brief, both continue in the real agents.
3. **Bulk actions.** Delete, export, transfer and hand off up to 100 sessions.
    - Done when: a batch with one failing session finishes the others, and one undo restores everything.
4. **OpenCode.** Report, fixtures, reader, then writes and transfer. First of the new agents, because its format is the best known.
    - Done when: AC-1 to AC-4 and AC-6 to AC-9 pass for it.
5. **Cursor CLI and Cursor.** Report, fixtures, readers, then a spike for each, then writes where the spike says yes.
    - Done when: AC-1 to AC-4 pass for both, and AC-6 to AC-9 for each that can be written to.
6. **Antigravity and Antigravity CLI.** The same steps, with one spike.
    - Done when: as for Cursor.
7. **Sync groups.** After the agents, so that a group can hold all of them.
    - Done when: drift made by hand in one place is shown, fixed with one plan, and undone.
8. **Shared history.** The wizard of section 10.4.
    - Done when: two profiles show the same sessions in Claude Code, and undo gives each its own back.
9. **Release.** AC-16 and AC-17 pass, plus the manual checklist with the real agents; tag `v0.3.0`.

Items 2, 3, 7 and 8 don't depend on the new agents, and 4 to 6 don't depend on each other. If one agent is held up, the others go on.

**How it reaches `main`.** An adapter declares a write capability only when its fault tests pass (ADR-18). Half-built writes are therefore never offered, no switch is needed, and any finished step can go out in a release of its own when the maintainer wants one.

### 20.4 After v0.3

- **R4 (v1.0):** Windows support (file locking and path tests), usage stats, git skill import, secret references, full docs.
- **Later, no release set:** skill editor (FR-SKL-08), MCP health check (FR-MCP-10), sharing a handoff (FR-SHR-08), launch commands (FR-ACC-06), API tokens (FR-AUTH-08), and the two GitHub Copilot adapters (section 5.8).

## 21. Design decisions and open items

The decisions below are binding. ADR-17 to ADR-21 are for R3 and were proposed with its plan on 29 December 2026. Each one becomes a file in `docs/adr/` when the repo is created; reversing one needs a new ADR.

### 21.1 Decisions

| ID     | Decision                                                                                                   | Alternatives considered                                                                                                           | Reason                                                                                                                                                                                                                  |
| ------ | ---------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ADR-1  | Python 3.11+ backend, FastAPI, one process                                                                 | Node/TypeScript; Go; Rust                                                                                                         | `uvx` install, built-in SQLite, easy for data and ML users to contribute; matches SRS 2.3                                                                                                                               |
| ADR-2  | Local web app served by the backend                                                                        | Tauri or Electron desktop app                                                                                                     | Works on servers and in Docker, no installer or code signing; a desktop wrapper can come later                                                                                                                          |
| ADR-3  | Adapters return plans; only the engine writes                                                              | Each adapter writes its own files                                                                                                 | One place for snapshots, guards and rollback; adapters stay simple and testable                                                                                                                                         |
| ADR-4  | `index.db` (disposable cache) separate from `history.db` (durable journal)                                 | One database                                                                                                                      | The cache can be dropped on any schema change; history never is                                                                                                                                                         |
| ADR-5  | SQLite FTS5, `unicode61` tokenizer                                                                         | Trigram tokenizer; Tantivy; Meilisearch                                                                                           | No extra service, fast enough for the targets; trigram can be added later for substring search in code                                                                                                                  |
| ADR-6  | Own transfer engine, inspired by session-migrate                                                           | Depend on session-migrate                                                                                                         | SRS constraint C-3; full control of the UIR and the safety layer                                                                                                                                                        |
| ADR-7  | One data folder `~/.tether`, override with `TETHER_HOME`                                                   | XDG folders split by type                                                                                                         | Easy to back up, mount in Docker and explain                                                                                                                                                                            |
| ADR-8  | Two-step plan and apply API with expiring plans                                                            | Direct write endpoints with a `dry_run` flag                                                                                      | The preview the user approves is exactly what runs; conflicts are caught by hashes                                                                                                                                      |
| ADR-9  | shadcn/ui + Tailwind, TanStack Router and Query                                                            | MUI; Mantine; Redux                                                                                                               | Accessible primitives in the repo, small bundle, server state separated from UI state                                                                                                                                   |
| ADR-10 | A Claude Desktop session is merged with its Claude Code transcript as one session                          | Show them as two sessions                                                                                                         | One conversation should appear once; the Desktop pointer becomes a source of that session                                                                                                                               |
| ADR-11 | Prefer an agent's own import path when one exists (Codex's Claude importer)                                | Always write native files                                                                                                         | Less format risk; Tether.ai writes files only as a fallback                                                                                                                                                             |
| ADR-12 | Share sessions as a `.tether` zip file holding the UIR with native records; the user moves the file        | Hosted share links; commit sessions into the repository under `.tether/`                                                          | No server and works over any channel (SRS C-1); native records make same-agent imports lossless; committing to git would put private history in shared repos by default                                                 |
| ADR-13 | Website written by hand in React (React Router 8, prerendered), published to GitHub Pages at each merge into `main` that touches `site/`, apart from the release of the app | Astro Starlight built from `docs/`; MkDocs Material; Docusaurus | A brand of its own and pages that show the product instead of rendering Markdown; the documentation describes the full app and can be fixed at once, without a release; the web app and the site share the Node toolchain |
| ADR-14 | A single admin account with a password and server-side sessions protects the whole app, on localhost too   | A start-up token in the opening URL only; trust anyone who can reach `127.0.0.1`; several users with roles; OAuth or OIDC sign-in | One mental model for local, Docker and homelab use, as in Portainer; stops other local users and exposed ports; no external identity provider to run; multi-user can be added later without changing the session design |
| ADR-15 | A newer or unreadable agent version blocks nothing and is not warned about; the people who run Tether.ai decide (17 December 2026, warning removed 19 December 2026) | Switch that agent to read-only; block only when a record type is unknown | Agents update far more often than Tether.ai releases; every write is previewed, snapshotted, verified and can be undone |
| ADR-16 | From a container, Claude Code and Codex session writes are allowed on the session's own file age, with a running agent only a warning; A change to a Claude Desktop account, whole or by session, only warns (17, 20 and 21 December 2026) | No writes from a container; `pid: host` in the Compose file | A container cannot see host processes, and the Desktop app leaves no lock file to check; sharing the host's process list widens what the container can do |
| ADR-17 | A session goes into OpenCode as database rows written by the engine, the same rows its own `session import` writes. A test imports one session both ways and compares them | Run `opencode session import` (ADR-11) | The command writes through OpenCode's background service, where the engine can't take a snapshot, check the result or undo it; it isn't available in a container either |
| ADR-18 | An agent is writable only after a spike in the real agent and its fault tests; until then its adapter doesn't declare the capability. An agent that fails the spike ships read-only, with handoff | Guess the format and warn; hide unfinished writes behind a switch | A session the agent can't open is worse than none. The capability already decides what the screens offer, so nothing else is needed |
| ADR-19 | For a database that also holds credentials, a snapshot keeps only the changed rows | A full copy, as for other databases; a full copy with the secret tables emptied | A token must never be copied into Tether.ai's data folder. Undo uses the rows anyway |
| ADR-20 | Sync groups never change anything by themselves: Tether.ai shows the drift and a person applies the fix | Sync in the background after each scan | Every change to an agent's files is previewed first; a mistake in the source would otherwise reach every agent at once |
| ADR-21 | A `move` action renames within one file system, and undo renames back | Copy to the new place, then delete | A Claude Code history can be larger than the snapshot limit (1.5 GB on the maintainer's computer, with a limit of 2 GB) |

### 21.2 Open items

- [x] M2 spike, first pass: all agents inspected on one machine, reports in `docs/formats/`.
- [ ] M2 spike, second pass: create the extra sessions listed at the end of `docs/formats/README.md` and close the TBV items in each report.
- [ ] M2 spike: Claude Code and Codex tool names for the first tool map.
- [ ] GitHub Copilot app (section 5.8): on a real install, confirm the `client_name` values, the shared MCP and skills files, and whether the app keeps data of its own that the adapter should read or must never read.
- [x] Package name `tether-hub` on PyPI; repository and image `tether-ai` (decided 14 December 2026).
- [x] License: MIT (decided 14 December 2026).
- [x] Handoff model providers in the first version: Anthropic, and any OpenAI-compatible URL (decided 29 December 2026).
- [ ] Writes for the Cursor desktop app: v0.3 ships without them. Its spike needs a person signed in to a separate data folder (section 5.7).
- [ ] Named API tokens for scripts that call the HTTP API (FR-AUTH-08, later: created in Settings, shown once, stored hashed).
- [x] SRS: authentication requirements added in SRS 0.3 (section 8.3, FR-AUTH-01 to 08, NFR-SEC-01 to 04, AC-15).
- [ ] UI design: add the `/setup` and `/login` screens and the Settings → Account tab.
- [ ] Windows: file locking during atomic replace, and path handling (before R4).
