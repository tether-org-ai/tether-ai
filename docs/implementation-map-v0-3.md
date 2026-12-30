# Implementation map · v0.3

The plan for **v0.3, the other agents, handoff and sync** (release R3 of the [SRS](SRS.md), section 12). It follows on from the [v0.2 map](implementation-map-v0-2.md) and keeps its rules: each task is **one commit** that ticks its own box here. Each tier ends with the full Python checks and **one pull request** to `main`, merged with a merge commit once CI is green. Pull request titles are plain text. A release is merged only with the maintainer's go-ahead.

- **Owner:** 🤖 Claude (implementation), 🧑 maintainer (accounts, decisions, manual checks).
- **Detail:** a task ticked here is done on `main`; a box left open says what is missing and who has to do it.
- **Source of truth:** [SRS](SRS.md) for what, [SDD](SDD.md) for how (section 20.3 for the breakdown), [agent formats](formats/README.md) for each agent's files.
- **Order:** features that work for Claude and Codex first, because they wait for nobody; then one agent at a time, the best known format first; then sync, which needs all the agents.

| Tier | What | Needs |
|---|---|---|
| 19 | Groundwork and test sessions | nothing |
| 20 | Path remap and handoff | 19.2.1 |
| 21 | Bulk actions | 20 |
| 22 | OpenCode | 19 |
| 23 | Cursor CLI and Cursor | 19 |
| 24 | Antigravity and Antigravity CLI | 19 |
| 25 | Gemini CLI | 19, and D5 |
| 26 | Sync groups | D4; the agents that are ready |
| 27 | Shared history | nothing |
| 28 | Release v0.3.0 | all of the above |

Tiers 22 to 25 don't depend on each other. If one agent is held up, the others go on.

## Rules for v0.3

- **Read before write.** An agent gets its reader, with fixtures from real sessions, before any code that changes its files. None of these agents has a reader today.
- **A spike before a writer.** A session written by Tether.ai has to be listed, opened and continued by the real agent, in a sandbox profile. If not, the agent stays read-only and gets handoff instead (ADR-18).
- **No switch for unfinished writes.** An adapter declares a write capability only when its fault tests pass, so `main` can be released at any time.
- **A credential never leaves the agent's file.** Not in a snapshot, a temporary copy that is kept, a log, a fixture or a shared session (ADR-19).
- **Reading leaves nothing behind.** No `-wal` or `-shm` file is created in an agent's folder.
- **Everything from v0.2 stays:** only the engine writes (ADR-3), same-agent edits keep the original lines or rows, and tests never touch real agent folders.

## Decisions

D4 to D9 were proposed with this plan and confirmed by the maintainer on 29 December 2026. The maintainer can still change any of them before its tier begins.

| # | Question | Decision |
|---|---|---|
| D4 | Skills and MCP servers are a read-only beta until sessions are complete. Do sync groups end that? | **Only for sync groups.** They come after all session work, and the other buttons on those two screens stay off |
| D5 | Gemini CLI has accepted only company licences and paid API keys since 18 June 2026. Is its adapter still worth building? | **Yes, last of the agents.** Without a licence or key to make test sessions, it moves out of v0.3 and doesn't hold up the release |
| D6 | What if Cursor or Antigravity can't be written to? | **They ship read-only, with handoff.** It is not a reason to delay v0.3 |
| D7 | One release at the end, or several? | **Any finished tier can go out alone** when the maintainer asks, with the version number they choose. v0.3.0 is the last one |
| D8 | Which providers can write a handoff summary? | **Anthropic, and any OpenAI-compatible URL**, which covers OpenAI and local models. Off until the person sets one up; the rules summariser needs none |
| D9 | What else that the SRS had in R3 is left out? | **Launch commands, sharing a handoff and API tokens**, all "Could", together with the skill editor and the MCP health check the maintainer left out |

## Tier 19 · Groundwork

Goal: a third agent can be added without touching anything outside its adapter, and its sessions can live in a shared database.

### Phase 19.1 · Plan

| ID | Task | Owner | Done when |
|---|---|---|---|
| 19.1.1 | [x] v0.3 broken down in the SDD (5.7, 8.9, 9.3, 9.4, 10.3, 10.4, 20.3, ADR-17 to 21); SRS 0.30 says the same | 🤖 | the documents agree |
| 19.1.2 | [x] Confirm or change D4 to D9 | 🧑 | written in the table above |

### Phase 19.2 · Ready for more agents

| ID | Task | Owner | Done when |
|---|---|---|---|
| 19.2.1 | [x] No list of two agents in the code: the Send to dialog, the shared session page and `domain/transfer.py` ask for the capability instead | 🤖 | a fake third adapter is offered as a target in the API and web tests |
| 19.2.2 | [x] Sessions in one database are stamped by their own rows, not by the file | 🤖 | changing one session reads that one again and no other |
| 19.2.3 | [x] Reading a WAL database leaves no file behind and works in a read-only folder (SDD 5.7), for Codex's databases too | 🤖 | the folder listing is the same before and after; a read-only folder test |
| 19.2.4 | [x] Snapshots of a database with credentials keep only the changed rows (ADR-19) | 🤖 | a planted token is in no file of the data folder after a write and its undo; the fault suite passes |
| 19.2.5 | [x] The contract suite covers stores in a database: list, read, write, undo, transfer | 🤖 | the fake adapter passes it |

### Phase 19.3 · Test sessions

The sessions on the maintainer's computer hold almost no tool calls for these agents, and every writer needs them.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 19.3.1 | [ ] The OpenCode, Cursor and Antigravity parts of [test-sessions.md](formats/test-sessions.md), in `~/tether-sandbox` | 🧑 | "sessions are ready" |
| 19.3.2 | [x] Add Gemini CLI to test-sessions.md | 🤖 | the checklist has its part |
| 19.3.3 | [ ] Install Gemini CLI, sign in with a licence or a paid API key, and run its part (D5) | 🧑 | "sessions are ready", or D5 says it is left out |

## Tier 20 · Path remap and handoff

Goal: continue a conversation in another folder, or from a short brief, in any agent (FR-SES-12, FR-SES-13; SDD 9.3 and 9.4).

### Phase 20.1 · Path remap

Transfers, worktree sessions and shared sessions already rewrite paths. This adds the rest.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 20.1.1 | [x] The preview says how many values were rewritten; the typed folder has to exist | 🤖 | tests for the count, a missing folder and `/api` next to `/api2` |
| 20.1.2 | [x] Fork into another folder, for Claude Code, Claude Desktop and Codex: `tether fork --cwd` | 🤖 | the fork is listed under the new folder; the original's hash is unchanged |
| 20.1.3 | [x] The same in the web app's Fork dialog | 🤖 | web test |

### Phase 20.2 · Handoff by rules

| ID | Task | Owner | Done when |
|---|---|---|---|
| 20.2.1 | [x] The brief: goal, last requests, files touched, commands run, last error, current state; at most 8,000 characters; text added by the agent left out | 🤖 | expected briefs for the Claude and Codex fixtures, a compacted session included |
| 20.2.2 | [x] A new session in the target that starts with the brief; the same agent is allowed | 🤖 | the session reads back with one user message; undo removes it |
| 20.2.3 | [x] `HANDOFF.md` in the project folder; an existing file is shown as a diff; refused with the reason in a container | 🤖 | tests for the three cases |
| 20.2.4 | [x] The command that starts each agent in the folder with the brief (`start_command`) | 🤖 | the command is right for a folder with spaces and quotes |
| 20.2.5 | [x] `tether handoff` | 🤖 | CLI tests, `--print` and `--dry-run` included |
| 20.2.6 | [x] Web: "Whole conversation" or "Short brief" in Send to; the brief can be edited before the preview | 🤖 | web tests; a flow in `make accept` |

### Phase 20.3 · Summary by a model (optional for the person)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 20.3.1 | [x] Providers of D8; the key comes from an environment variable and is never stored or logged | 🤖 | tests against a local fake server; a planted key is in no log |
| 20.3.2 | [x] Before each call: the destination, the size, the text to hide, and a confirmation | 🤖 | nothing is sent without it, from the CLI too |
| 20.3.3 | [x] A failed call falls back to the rules brief and says so | 🤖 | tests for a timeout and a refusal |

### Phase 20.4 · Check

| ID | Task | Owner | Done when |
|---|---|---|---|
| 20.4.1 | [ ] A forked session in a new folder, and one started from a brief, continue in Claude Code, Claude Desktop and Codex | 🧑 | every line ticked |

## Tier 21 · Bulk actions

Goal: act on up to 100 sessions at once (FR-SES-16; SDD 8.9).

| ID | Task | Owner | Done when |
|---|---|---|---|
| 21.1 | [x] Delete several sessions as one plan with one undo; a session in use is left out and named | 🤖 | after undo every file is identical; the fault suite passes |
| 21.2 | [x] The preview says how much space the snapshot needs; refused when there isn't enough | 🤖 | tests with a small fake disk |
| 21.3 | [x] Transfer and hand off several sessions: one plan each, one job, a `batch` id in the journal | 🤖 | one failing session doesn't stop the others; `tether undo <batch>` takes back all |
| 21.4 | [x] Export several sessions as a zip | 🤖 | names don't clash; no agent file changes |
| 21.5 | [x] The CLI takes several keys | 🤖 | CLI tests |
| 21.6 | [x] Web: checkboxes in the sessions list, a bar with the actions, and a result for each session | 🤖 | web tests; keyboard and screen reader checks; a flow in `make accept` |

## Tier 22 · OpenCode

Goal: OpenCode's sessions read, changed and exchanged with the other agents, CLI and desktop as one agent.

### Phase 22.1 · Report and fixtures

| ID | Task | Owner | Done when |
|---|---|---|---|
| 22.1.1 | [x] Inspect the new sessions and update [opencode.md](formats/opencode.md): sub-agents, forks, `session_part`, and the import format from OpenCode's public source | 🤖 | no open item left that blocks reading or writing |
| 22.1.2 | [x] Scrubbed fixture home, from sandbox sessions only; the credential tables empty | 🤖 | the leftover check passes |

### Phase 22.2 · Reader

| ID | Task | Owner | Done when |
|---|---|---|---|
| 22.2.1 | [x] Profile and account labels; `credential.value`, tokens and `env_secret` can't be selected | 🤖 | a query for them is refused by SQLite |
| 22.2.2 | [x] List sessions: title, folder, times, models, archived; sub-agent sessions under their parent | 🤖 | expected metadata matches |
| 22.2.3 | [x] Messages into the UIR: text, reasoning, tool pairs, compaction, model switches; unknown types kept | 🤖 | expected UIR matches |
| 22.2.4 | [x] CLI or Desktop label, resume command, skills and MCP servers | 🤖 | contract tests pass; no clear secret in any output |
| 22.2.5 | [x] Register it; Compose mount; README table and its test; quick start | 🤖 | AC-1 to AC-5 pass with three agents |

### Phase 22.3 · Writer

| ID | Task | Owner | Done when |
|---|---|---|---|
| 22.3.1 | [x] Spike in a sandbox database: a written session is listed, opened and continued, with the background service running | 🤖 🧑 | the result is in the report; go or no-go |
| 22.3.2 | [x] The rows written equal those of `opencode session import` for the same session (ADR-17) | 🤖 | the comparison test passes |
| 22.3.3 | [x] Delete, rename, edit text, prune and fork | 🤖 | after undo every row is identical; the fault suite passes |
| 22.3.4 | [x] Transfer to and from Claude and Codex, with tool maps; send again updates the same session | 🤖 | AC-8 for each pair |
| 22.3.5 | [x] Share and add a shared session | 🤖 | AC-13 with OpenCode as the target |
| 22.3.6 | [x] MCP servers and skills: the write side that sync groups need | 🤖 | AC-9 for OpenCode; comments and other keys of the file are kept |
| 22.3.7 | [ ] Delete and undo, fork, transfer and handoff in the real CLI and desktop app | 🧑 | every line ticked |

## Tier 23 · Cursor CLI and Cursor

Goal: two agents with two stores and one message format. The CLI comes first: each of its sessions has its own folder, so less can go wrong.

### Phase 23.1 · Report and fixtures

| ID | Task | Owner | Done when |
|---|---|---|---|
| 23.1.1 | [x] Inspect the new sessions and update [cursor.md](formats/cursor.md): tool calls and results, images, the protobuf fields a session needs, what a delete removes | 🤖 | no open item left that blocks reading |
| 23.1.2 | [x] Scrubbed fixtures for both, without encryption keys or logins | 🤖 | the leftover check passes |

### Phase 23.2 · Readers

| ID | Task | Owner | Done when |
|---|---|---|---|
| 23.2.1 | [x] A shared reader for message blobs and their protobuf list; unknown fields are ignored | 🤖 | expected UIR matches; a damaged blob hides only its own message |
| 23.2.2 | [x] Cursor CLI: list from `meta.json`, read, label, resume command | 🤖 | contract tests pass |
| 23.2.3 | [x] Cursor: list from `composerHeaders`, folder from the workspace, archived; the text mirror when the blobs can't be read | 🤖 | contract tests pass |
| 23.2.4 | [x] The keys the report forbids can't be read: `cursorAuth/*`, `secret://*`, `mcpOAuth.*`, the encryption keys | 🤖 | planted values are in no output, index or log |
| 23.2.5 | [x] Skills, MCP servers and account labels; register both; Compose mounts; README | 🤖 | AC-1 to AC-5 pass |

### Phase 23.3 · Spikes

| ID | Task | Owner | Done when |
|---|---|---|---|
| 23.3.1 | [x] Cursor CLI: write a copied session into a sandbox `GROK_HOME`, list it, open it, continue it | 🤖 🧑 | go or no-go in the report |
| 23.3.2 | [ ] Cursor: the same in a separate user data folder, with the app open and closed; does it write over the change? | 🤖 🧑 | go or no-go in the report |

### Phase 23.4 · Writers (only for a "go")

| ID | Task | Owner | Done when |
|---|---|---|---|
| 23.4.1 | [x] Delete and rename | 🤖 | after undo everything is identical; the fault suite passes |
| 23.4.2 | [x] Fork, prune, edit text | 🤖 | the same |
| 23.4.3 | [x] Transfer both ways, share and add, with tool maps | 🤖 | AC-8 for each pair |
| 23.4.4 | [x] `~/.cursor/mcp.json` and the skills folder, one column for both agents | 🤖 | AC-9 for Cursor |
| 23.4.5 | [x] For a "no-go": writes aren't offered, the screen says why, and Send to offers the brief | 🤖 | tests; AC-17 in its second form |
| 23.4.6 | [ ] The same checks as 22.3.7, in the real Cursor and Cursor CLI | 🧑 | every line ticked |

## Tier 24 · Antigravity and Antigravity CLI

Goal: two agents that share one reader. Reading is safe to plan; writing is the least certain part of v0.3.

### Phase 24.1 · Report, fixtures and readers

| ID | Task | Owner | Done when |
|---|---|---|---|
| 24.1.1 | [x] Inspect the new conversations and update [antigravity.md](formats/antigravity.md): more step types, artifacts, sub-agents, conversations without a transcript | 🤖 | no open item left that blocks reading |
| 24.1.2 | [x] Scrubbed fixtures for both | 🤖 | the leftover check passes |
| 24.1.3 | [x] List from the summaries database, each conversation once, under the app that owns it; without that database, from the conversation files | 🤖 | expected metadata matches, both ways |
| 24.1.4 | [x] Messages from the transcript; without one, "content not supported yet" | 🤖 | expected UIR matches |
| 24.1.5 | [x] Skills, MCP servers, account label; `~/.config/Antigravity`, the keyring and `plugin-secrets.json` are never opened | 🤖 | reading a denied file raises |
| 24.1.6 | [x] Register both; Compose mounts; README | 🤖 | AC-1 to AC-5 pass |

### Phase 24.2 · Spike and writers

| ID | Task | Owner | Done when |
|---|---|---|---|
| 24.2.1 | [ ] Spike: a conversation copied under a new id, then one built from another agent's session, in a sandbox `--gemini-dir` | 🤖 🧑 | go or no-go in the report, one answer for each |
| 24.2.2 | [x] Delete and rename; the summaries database is never written | 🤖 | undo restores every file; the app's list is right after a restart |
| 24.2.3 | [ ] For a "go": fork, transfer both ways, share and add | 🤖 | AC-7 and AC-8 |
| 24.2.4 | [x] For a "no-go": as 23.4.5 | 🤖 | AC-17 in its second form |
| 24.2.5 | [x] `~/.gemini/config/mcp_config.json` and its skills folder, one column for both agents | 🤖 | AC-9 for Antigravity |
| 24.2.6 | [ ] The same checks as 22.3.7, in the real app and `agy` | 🧑 | every line ticked |

## Tier 25 · Gemini CLI

Goal: the adapter from start to finish. Its format is public and close to Claude Code's, one JSONL file per session. Starts only when D5 is settled and 19.3.3 is done.

**Left out of v0.3 (D5):** there were no sessions to build it from (19.3.3 was not done), so these tasks stay open and move to a later release.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 25.1 | [ ] Format report `formats/gemini-cli.md` from real sessions and the public source, credentials and automatic clean-up included | 🤖 | no open item left that blocks reading or writing |
| 25.2 | [ ] Scrubbed fixtures | 🤖 | the leftover check passes |
| 25.3 | [ ] Reader: `$set`, `$patch` and `$rewindTo` applied, sub-agents, thoughts, tool calls, resume command | 🤖 | expected UIR matches |
| 25.4 | [ ] Skills, MCP servers, account; register; Compose mount; README | 🤖 | AC-1 to AC-5 pass |
| 25.5 | [ ] Spike, then delete, rename, edit, prune, fork | 🤖 🧑 | go or no-go in the report; the fault suite passes |
| 25.6 | [ ] Transfer both ways, share and add | 🤖 | AC-8 for each pair |
| 25.7 | [ ] `~/.gemini/settings.json` and the skills folder | 🤖 | AC-9 for Gemini CLI |
| 25.8 | [ ] AC-11 in `make accept`; the same checks as 22.3.7 in the real CLI | 🤖 🧑 | AC-11 passes; every line ticked |

## Tier 26 · Sync groups

Goal: chosen skills and MCP servers stay the same in chosen places, and nothing changes without a click (FR-SKL-07, FR-MCP-09; SDD 10.3). Starts when D4 is settled.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 26.1 | [x] Groups in `config.toml`: read, save, remove; comments and other settings kept | 🤖 | round-trip tests |
| 26.2 | [x] Drift for each cell: same, differs, missing, not possible with the reason | 🤖 | table-driven tests, a remote server for Codex included |
| 26.3 | [x] "Fix drift" as one plan for skills and one for MCP servers; a place keeps the secrets it has | 🤖 | undo restores every file; a planted key is masked in the preview |
| 26.4 | [x] `tether skills sync` and `tether mcp sync`: show the drift, fix it | 🤖 | CLI tests, `--dry-run` included |
| 26.5 | [x] Web: groups on the Skills and MCP servers screens; the other buttons stay off (D4) | 🤖 | web tests; a flow in `make accept` |
| 26.6 | [ ] A synced skill and a synced server work in the real agents | 🧑 | every line ticked |

## Tier 27 · Shared history for Claude Code profiles

Goal: several Claude Code profiles show one history, set up by a guide and undone with one command (FR-ACC-05; SDD 10.4).

| ID | Task | Owner | Done when |
|---|---|---|---|
| 27.1 | [x] The `move` action in the engine: rename, undo, crash recovery (ADR-21) | 🤖 | the fault suite passes with it |
| 27.2 | [x] The path check and the watcher follow a linked `projects/` folder | 🤖 | a session in the shared folder can be renamed and is noticed when it changes |
| 27.3 | [x] The plan: checks, moves, links; refused when Claude Code is running, on two file systems, in a container, or when two profiles hold different versions of one session | 🤖 | a test for each refusal |
| 27.4 | [x] A shared session is listed once and shows every profile | 🤖 | counts match before and after |
| 27.5 | [x] Undo gives each profile its own back; newer sessions go to the first profile | 🤖 | after undo the folders are identical, plus the newer sessions |
| 27.6 | [x] `tether accounts share-history`, and the guide on the Accounts screen | 🤖 | CLI and web tests; a flow in `make accept` |
| 27.7 | [ ] Two real profiles: both list and resume the same sessions, and Claude Desktop still opens its own | 🧑 | every line ticked |

## Tier 28 · Release v0.3.0

| ID | Task | Owner | Done when |
|---|---|---|---|
| 28.1 | [ ] Run the current version of each agent on the sandbox; raise `tested_versions` and refresh the fixtures that moved. Checked on 2026-12-30 without a sign-in: Claude Code 2.1.358 (sessions read and round-trip, no new record type), Codex 0.180.0, OpenCode 2.5.1 and Cursor CLI 2.0.21 are covered. Still to run, signed in: Antigravity CLI 1.6.1 (tested: 1.5.30) and the two desktop apps | 🤖 🧑 | the contract suites pass |
| 28.2 | [x] AC-16 and AC-17 in `make accept`, and AC-1 to AC-15 again with all agents. AC-11 leaves with Gemini CLI (D5) | 🤖 | `make accept` passes |
| 28.3 | [x] A first scan with every agent stays within the limits of SRS section 10 | 🤖 | the benchmarks pass |
| 28.4 | [ ] README, quick start, FAQ, handbook, SDD and SRS say what v0.3 does, and which agents are read-only | 🤖 | `tests/test_docs.py` passes |
| 28.5 | [ ] The website says the same, in a site-only change | 🤖 | the site's checks pass |
| 28.6 | [x] An upgrade from the last 0.2 release keeps the sign-in, the history and the undo | 🤖 | the upgrade test passes |
| 28.7 | [ ] Release: merge the release pull request, approve the PyPI step | 🧑 | 0.3.0 on PyPI and GHCR |

## Not in v0.3

- **Left out by the maintainer:** the skill editor (FR-SKL-08) and the MCP health check (FR-MCP-10).
- **Left out by D9:** launch commands (FR-ACC-06), sharing a handoff (FR-SHR-08), API tokens (FR-AUTH-08).
- **GitHub Copilot** (Copilot CLI and Copilot Chat): the reports exist, no release is set.
- **Moving a whole project in place:** a remap always makes a copy and never changes the original session.
- **Sync in the background or in both directions** (ADR-20).
- **R4:** Windows, usage stats, git skill import, secret references.
