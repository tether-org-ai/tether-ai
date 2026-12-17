# GitHub Copilot: sessions, accounts and how the surfaces relate

Source of truth for the `copilot-cli` and `copilot` adapters. Inspected on Linux, read-only, on 2026-12-15, with the
Copilot agent (`copilotVersion` 1.0.103-unstable) and VS Code with the GitHub Copilot Chat extension.

No credential file was opened and no conversation content is quoted here. Only file names, key names, value types and
non-private values (versions, ids' shapes, enum words) are recorded. Where the data on this machine was too thin to
tell, the text says **to be verified**.

The **GitHub Copilot app** (the desktop app) was not installed on this machine. What this report says about it was
added on 2026-12-17 from documents, not from inspection (section 2.5).

## 1. Two agents, by session store

| Agent id | Surface | Session store |
|---|---|---|
| `copilot-cli` | The `copilot` command, the **GitHub Copilot app** (desktop), and the VS Code Copilot **agent host** (CLI-style and background agent sessions started from VS Code) | `~/.copilot/session-state/<session-id>/` |
| `copilot` | Copilot Chat in VS Code (Ask, Edit and Agent modes in the chat panel) | `<VS Code user dir>/workspaceStorage/<hash>/chatSessions/<session-id>.jsonl`, and `globalStorage/emptyWindowChatSessions/` for windows with no folder |

Following the rule "one agent per place where sessions live", these are two agents. They share a GitHub login and
nothing else on disk.

**The surprise:** the `vscode-agent-host` sessions. All 3 session folders with data under `~/.copilot/session-state/` on this
machine have `client_name: vscode-agent-host` in `workspace.yaml` (the other 3 folders are empty). They were
started from VS Code, but VS Code's agent host is the Copilot CLI engine, so they live in the CLI's store. So
**`copilot-cli` sessions carry a surface label, like Claude's**: `cli` for `client_name` `github/cli`, `desktop` for
`github/autopilot` (the Copilot app) and `vscode` for `vscode-agent-host`. Only the last was seen here: no CLI or app
session exists on this machine and the `copilot` binary is not on `PATH`. The other two values come from third-party
research (section 2.5) and are **to be verified**. Any other value is `unknown`.

Whether an environment variable moves `~/.copilot` (such as `COPILOT_HOME`) is **to be verified**.

## 2. Copilot CLI store (`~/.copilot/`)

```
~/.copilot/
  session-state/
    <session-id>/                 uuid
      workspace.yaml              session metadata (plain YAML, flat keys)
      events.jsonl                the full event log, one JSON object per line
      checkpoints/index.md        checkpoint index; 001-<slug>.md files hold compaction summaries
      session.db                  optional, per-session SQLite (present in 1 of 3 sessions)
      files/  research/           artifacts the agent wrote for the session (empty here)
    .session-operation-locks/     lock files, ignore
  mcp-config.json                 MCP servers (see 5)
  installed-plugins/              plugins (empty here)
  ide/<uuid>.lock                 a running IDE connection, ignore
  logs/process-<ms>-<pid>.log     one log per process, ignore (can contain content)
  chats/                          empty here
  .cache/                         ignore
```

Not present on this machine: `config.json` (where the CLI keeps its settings and, in some versions, login names; **not
opened**) and `session-store.db` (GitHub documents a cross-session SQLite database behind `/chronicle`). The adapter
must not depend on either. Sessions are fully described by `workspace.yaml` and `events.jsonl`.

Three of the six session folders are empty (created, never used). They are not sessions and must be skipped.

### 2.1 `workspace.yaml`

Flat `key: value` lines. Keys seen:

| Key | Notes |
|---|---|
| `id` | the session id, equals the folder name |
| `cwd`, `git_root` | absolute paths |
| `repository` | `owner/name` when in a GitHub repo |
| `host_type` | `github` seen |
| `branch` | git branch at start |
| `client_name` | the surface. `vscode-agent-host` seen; `github/cli` and `github/autopilot` reported (section 2.5) |
| `name` | the title. `user_named: false` means it was generated from the first prompt |
| `user_named`, `summary_count`, `fork_count` | `false`, `0`, `0` |
| `created_at`, `updated_at` | ISO 8601 UTC with milliseconds |

`updated_at` is **not** the last write: in both sessions checked it was seconds after the first turn, while events
continued for another day. Use the last event's `timestamp` as the session's updated time, and fall back to
`updated_at` only when the log is empty.

### 2.2 `events.jsonl`

One event per line: `{"type", "data", "id", "timestamp", "parentId"}`. `id` is unique and `parentId` links events into a
tree (137 of 139 and 319 of 323 events have a parent that exists; the others are roots, one per turn group). Events are
append-only. The first event is `session.start`, the last is usually `session.shutdown`
(`shutdownType: routine` seen); a log with no shutdown means the session is live or was killed.

Event types seen (counts from the largest session, 2,741 lines):

| Type | Role in the UIR |
|---|---|
| `session.start` | `data.sessionId`, `version` (1), `producer` (`copilot-agent`), `copilotVersion`, `selectedModel`, `autoTier`, `context` (`cwd`, `gitRoot`, `repository`, `hostType`, `repositoryHost`, `branch`, `headCommit`) |
| `user.message` | a user message: `content` (what was typed), `transformedContent` (what was sent, with context added), `attachments` (`type`, `path`, `displayName`), `messageId`, `turnId`, `interactionId` |
| `system.message` | system prompt text, `role`. Becomes a `system` message, **not indexed** |
| `assistant.turn_start` / `assistant.turn_end` | bracket one model turn, `turnId` |
| `assistant.message` | an assistant message: `content`, `toolRequests[]` (`toolCallId`, `name`, `arguments`, `type`, `intentionSummary`, `toolTitle`), `model`, `messageId`, `reasoningText` (when present), plus `reasoningOpaque` and `encryptedContent`, which are encrypted reasoning blobs. **Keep them in native, never render or index** |
| `tool.execution_start` | `toolCallId`, `toolName`, `arguments`, `toolTitle`; bash calls add `shellToolInfo` |
| `tool.execution_complete` | `toolCallId`, `success`, `result.content` (and `result.detailedContent` on some), `toolTelemetry` |
| `permission.requested` / `permission.completed` | an approval round trip; `result` and `decisionSource`. Not messages |
| `session.usage_record` | per-call token and cost counts: `inputTokens`, `outputTokens`, `cacheReadTokens`, `reasoningTokens`, `cost`, `model`, `duration` |
| `session.usage_checkpoint`, `session.auto_mode_resolved` | accounting and automatic model choice (`chosenModel`, `selectionReason`) |
| `session.compaction_start` / `session.compaction_complete` | context compaction. The summary lands in `checkpoints/` |
| `skill.invoked`, `skill.context_delivered_ref` | a skill was used |
| `external_tool.requested` / `external_tool.completed` | an external (MCP or IDE) tool call |
| `hook.start` / `hook.end` | hooks ran (`hookType`, `success`). About 1 in 6 lines. Not messages |
| `model.*` (`turn_started`, `model_call_started`, `model_call_success`, `message`, `response`, `turn_ended`, `messages_snapshot`, `captured_assignment_context`) | a trace of the raw model calls. `model.messages_snapshot` repeats the whole conversation, so it is large. **Not messages, not indexed** |
| `session.shutdown` | totals: `totalPremiumRequests`, `totalNanoAiu`, `tokenDetails`, `modelMetrics`, `codeChanges`, `currentTokens`, `eventsFileSizeBytes` |

Mapping to UIR:

- `user.message` becomes a `user` message with `data.content` as text. `transformedContent` is kept in native only.
- `assistant.message` becomes an `assistant` message: `content` as a text block, each `toolRequests[]` item as a tool
  call block, `reasoningText` as a thinking block.
- `tool.execution_complete` becomes a `tool` message with a result block paired by `toolCallId`.
- Every other type goes to `passthrough`, verbatim.
- The active path follows `parentId`. No rewind records were seen. **To be verified** for forks (`fork_count` exists in
  `workspace.yaml`).
- Tool names seen: `bash`, `apply_patch`, `glob`, `rg`, `view`. Other names pass through unchanged.
- The user's own words are `user.message.data.content`. A tool-originated prompt has `delivery` other than `idle`
  (**to be verified**).

File size: 19 MB for a 2,741-line session, because of the `model.messages_snapshot` lines. GitHub reports `events.jsonl`
files of 500 MB making `copilot --resume` slow. The adapter must **stream** the file line by line, and the scanner must
skip `model.*` payloads without keeping them.

### 2.3 Live and fingerprint

- Fingerprint: size and mtime of `events.jsonl` plus `workspace.yaml`.
- Live: a session is live when its `events.jsonl` was written in the last 10 seconds and has no `session.shutdown`.
  Whether a lock file is written per running session is **to be verified** (`session-state/.session-operation-locks/`
  was empty).
- Resume (documented by GitHub): `copilot --resume <id>` or `copilot --continue` in the session's `cwd`.

### 2.4 Session folder rules

- Skip folders with neither `events.jsonl` nor `workspace.yaml`.
- A folder with `workspace.yaml` and no `events.jsonl` is an empty session: skip, do not error.
- Skip any line that is not valid JSON and count it, do not fail the session.

### 2.5 The GitHub Copilot app (desktop)

Not inspected. Two kinds of source, which are not equally reliable:

- **GitHub's documentation.** The app runs on Windows, macOS and Linux
  ([the app](https://docs.github.com/en/copilot/concepts/agents/github-copilot-app)). The app and Copilot CLI "store the
  complete record of each session under `~/.copilot/session-state/`", keep a subset in `~/.copilot/session-store.db`,
  and sync locally run sessions to the GitHub account by default
  ([session data](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/chronicle)). Deleting a session folder
  by hand leaves its rows in `session-store.db`.
- **Third-party research**, on app build 1.1.30
  ([DoubleAgent](https://seanthegeek.net/doubleagent/research/copilot-cli.html)). `workspace.yaml.client_name` is
  `github/autopilot` for the app and `github/cli` for the command. The app runs its sessions through a bundled Copilot
  CLI, and on Windows it was seen writing its MCP servers to `~/.copilot/mcp-config.json`.

Still unknown, all **to be verified**: whether the app keeps a data folder or database of its own (and whether that
folder holds credentials), where it keeps skills, how it reopens a given session, and the behaviour on Linux and macOS.

## 3. Copilot Chat in VS Code

Base folder: `~/.config/Code/User/` on Linux (`~/Library/Application Support/Code/User/` on macOS). VS Code forks
(Insiders, VSCodium, Cursor) use their own base folders. **Only stable VS Code is in v0.1.** Insiders is a profile
candidate (**to be verified**).

```
<User>/workspaceStorage/<hash>/
  workspace.json                      {"folder": "file:///path"} or {"workspace": "file:///x.code-workspace"}
  chatSessions/<session-id>.jsonl     one file per chat
<User>/globalStorage/
  emptyWindowChatSessions/<id>.jsonl  chats in a window with no folder open
  github.copilot-chat/
    session-store.db                  SQLite, empty here (see 3.2)
    ask-agent/ explore-agent/ plan-agent/ debugCommand/ copilot-cli-images/   agent working folders, ignore
    toolEmbeddings*                   caches, ignore
```

The `<hash>` is VS Code's own and is only meaningful through the `workspace.json` next to it. That file names the project.

### 3.1 `chatSessions/<id>.jsonl`

An append-only log of patches, not events. Each line is `{"kind": <n>, ...}`:

| `kind` | Shape | Meaning |
|---|---|---|
| `0` | `{"kind":0,"v":{...}}` | the session snapshot at creation: `version` (3), `creationDate` (epoch ms), `initialLocation` (`panel`), `responderUsername`, `sessionId`, `hasPendingEdits`, `requests[]`, `pendingRequests[]`, `inputState` (`mode`, `selectedModel`, `permissionLevel`, `inputText`, `attachments`, `selections`) |
| `1` | `{"kind":1,"k":[path...],"v":value}` | set the value at `path` inside the snapshot |
| `2` | not seen here | very likely an array push or splice (**to be verified**). This is how `requests` would grow |

To read a session: start from the `kind 0` object and apply every later line in order. Reading a patch log is a small
interpreter. It must reject a path that is not a string or integer list.

**Thin data warning.** All 9 chat files on this machine are 1 to 3 KB. Every one has `requests: []` and only `kind`
0 and 1 lines, so none holds a conversation. The request and response shapes (`requests[].message`,
`requests[].response[]`, tool invocations, edits, `modelId`) are **unknown**. They must be learned from a real chat
before the adapter's reader is written. The listing side is known (session id, `creationDate`, project from
`workspace.json`, title unknown).

### 3.2 `session-store.db`

`globalStorage/github.copilot-chat/session-store.db` is a SQLite file with the tables `sessions` (`id`, `cwd`,
`repository`, `host_type`, `branch`, `summary`, `agent_name`, `agent_description`, `created_at`, `updated_at`), `turns`
(`session_id`, `turn_index`, `user_message`, `assistant_response`, `timestamp`), `checkpoints`, `session_files`,
`session_refs`, and an FTS table `search_index`. All were empty here. It looks like a cross-session search index for
**agent-host sessions**, which are already readable from `~/.copilot`. Do not read it in v0.1. **To be verified**
whether it ever holds chats that exist nowhere else.

## 4. Accounts

- Both agents use the user's **GitHub** account (and, for Copilot, its plan). Neither exposes a second account on disk
  that was seen.
- **Where the login is stored is not recorded here.** The CLI's `config.json` and the system keyring may hold it, and
  neither was opened. The adapter reads **no** credential. The account shown for a profile is **not known** in v0.1,
  except where a non-secret field says it (**to be verified**: whether `config.json` has a `logged_in_users` list of
  login names, as GitHub's docs suggest, without tokens).
- Profile model: `copilot-cli` has one profile per `COPILOT_HOME` (default `~/.copilot`), shared by the command, the app and the agent host. `copilot` has one profile
  per VS Code user data folder (and per VS Code profile, **to be verified**).
- Cloud sync: GitHub syncs locally run sessions to the GitHub account by default. Tether.ai sees the local copy only. A
  later delete feature has to handle the synced copy and the rows in `session-store.db`, not only the folder.

## 5. MCP servers and skills

| What | Where | Notes |
|---|---|---|
| CLI MCP servers | `~/.copilot/mcp-config.json` | `{"mcpServers": {name: {...}}}`. Three entries seen: two with `url`, `type` and `tools` (remote), one with `command`, `args`, `env`, `type` and `tools` (local process). **Mask `env` and any `headers` values.** The `tools` key looks like a per-server tool allow-list (values not recorded), keep it in native. The Copilot app is reported to use the same file (section 2.5) |
| VS Code MCP servers | `<User>/mcp.json`, and `.vscode/mcp.json` per project | **To be verified**, not inspected |
| CLI skills | `~/.copilot/skills/` and `<project>/.github/skills/` | none on this machine, **to be verified** |
| CLI plugins | `~/.copilot/installed-plugins/` | empty here |
| Instructions | `<project>/.github/copilot-instructions.md`, `AGENTS.md` | not skills, ignore |

## 6. What the adapters need to remember

1. `copilot-cli` lists sessions from `session-state/*/`, reads them by streaming `events.jsonl`, and labels each with
   its surface from `workspace.yaml.client_name`.
2. A session folder without `events.jsonl` is empty, not broken.
3. Never read `config.json`, tokens, the keyring, `logs/`, or `model.*` payloads' encrypted fields. Keep
   `reasoningOpaque` and `encryptedContent` in native and out of every screen and index.
4. `copilot` reads a patch log. Until a real chat has been inspected, its adapter can list sessions (id, creation time,
   project) but cannot read messages, and the capability list must say so.
5. The two stores overlap in meaning, not in files: a VS Code chat in Agent mode may be recorded in both. Whether a
   chat appears in `chatSessions/` and in `~/.copilot` at once is **to be verified**. If it does, the sessions are
   shown twice and need no merge in v0.1.
6. The Copilot app is a surface of `copilot-cli`, not a third agent: same store, same reader, `desktop` label.

## 7. Test sessions still needed

Create these (see [test-sessions.md](test-sessions.md)), then re-inspect:

- [ ] **Copilot CLI** (`copilot` in a terminal, in the sandbox folder): prompt A (read and explain), prompt B (edit and
      run), then resume with prompt C. Confirms `client_name` for a CLI session and the live and resume behaviour.
- [ ] **GitHub Copilot app:** prompt A and prompt B in the sandbox folder, then check `client_name`, whether the app
  created any folder or database of its own, and whether it changed `mcp-config.json` after adding an MCP server.
- [ ] **VS Code Copilot Chat, Ask mode:** one prompt with a reply, in a folder window.
- [ ] **VS Code Copilot Chat, Agent mode:** prompt B, which produces tool calls and a file edit.
- [ ] **VS Code Copilot Chat in a window with no folder.**
- [ ] **A VS Code Agent-mode chat, then check** whether a folder also appeared in `~/.copilot/session-state/`.
- [ ] **Rewind or fork** one session in the CLI (`/fork` if offered).
- [ ] **Two GitHub accounts** if you have them: which file changes when you switch.
