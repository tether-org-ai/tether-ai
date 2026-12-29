# Implementation map · v0.2

The plan for **v0.2, safe writes** (release R2 of the [SRS](SRS.md), section 12). It follows on from the [v0.1 map](implementation-map.md) and uses its rules: each task is **one commit** on `dev` that ticks its own box here, and each phase ends with **one pull request** from `dev` to `main`, merged with a merge commit once CI is green. Pull request titles are plain text, so release-please does not count the merge as a second change. A release is merged only with the maintainer's go-ahead.

- **Owner:** 🤖 Claude (implementation), 🧑 maintainer (accounts, decisions, manual checks).
- **Detail:** every tier is broken into tasks. A task ticked here is done on `main`; a box left open says what is missing and who has to do it.
- **Source of truth:** [SRS](SRS.md) for what, [SDD](SDD.md) for how, [agent formats](formats/README.md) for each agent's files.
- **Order:** [agreed on 17 December 2026](superpowers/specs/2026-12-17-v0-2-order-design.md): Codex reading, then the safety engine, then one write feature at a time.

## Rules for v0.2

- **No write without the engine.** Adapters return plans and never write (ADR-3). No feature that changes agent files starts before Tier 11 is done, with its fault tests.
- **Writes stayed off until the release.** Until Tier 18, write routes and commands worked only with `TETHER_ENABLE_WRITES=1`, so that a patch release made from `main` shipped nothing half-built. Since 0.2.0 they are on.
- **Same-agent edits keep the original lines.** Fork, prune, edit and rename work on the source file's own lines. The UIR is rebuilt into native records only for transfer and import.
- **Compaction is a test case.** Every session write is tested on a compacted session: the chain across the compaction stays whole.
- **Tests never touch real agent folders.** Fixtures are scrubbed sessions from the sandbox folder only.

## Decisions

Made by the maintainer on 17 December 2026.

| # | Question | Decision |
|---|---|---|
| D1 | What happens when an agent is newer than the version Tether.ai was tested on? | **Nothing is blocked, and nothing is said.** Tether.ai shows the installed version and no longer warns about it; the people who run it decide which versions to trust. The same when the version cannot be read, as inside Docker (ADR-15, NFR-COMP-01; the warning was removed on 19 December 2026) |
| D2 | May a container write, although it cannot see the host's processes? | **Yes for Claude Code and Codex**, guarded by file age and lock files; any `sessions/<pid>.json` counts as running. No Claude Desktop writes from a container. The preview says the process check is not available (ADR-16) |
| D3 | How is Codex reading released? | **On its own, as 0.1.2**, with a `Release-As: 0.1.2` commit footer (a `feat` commit otherwise makes release-please propose 0.2.0) |

## Tier 9 · Groundwork

Goal: what v0.1 left open that writing would build on.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 9.1 | [x] Record D1 and D2 (ADR-15, ADR-16) and change the SRS | 🤖 | SRS 0.6; SDD says the same |
| 9.2 | [x] A newer or unreadable agent version warns and keeps the write capabilities | 🤖 | version tests |
| 9.3 | [x] `index.db` is created with mode 0600, like the rest of the data folder | 🤖 | a permission test |
| 9.4 | [x] Review the Dependabot alerts on `main` (3 moderate on 17 December) | 🤖 | each one fixed, or dismissed by the maintainer with a reason |
| 9.5 | [x] Add `Acceptance` and `Image` to the required checks on `main` (was 8.4.6 of v0.1) | 🧑 | listed in the ruleset |

## Tier 10 · Codex reading

Goal: Codex sessions, skills, MCP servers and accounts readable like Claude's, on both surfaces. Built from [formats/codex.md](formats/codex.md), shaped like phase 4.2 of the v0.1 map.

### Phase 10.1 · Test sessions, format report and fixtures

On 17 December the maintainer's Codex folder already held sessions from the desktop app and the CLI, but **none with a tool call**. The adapter's tool handling and Tier 16 need them.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 10.1.1 | [x] 🧑 In `~/tether-sandbox`, run prompts A, B and C of [test-sessions.md](formats/test-sessions.md) in the ChatGPT desktop app (Codex mode) and B in the CLI; archive one | 🧑 | "sessions are ready" |
| 10.1.2 | [x] Re-inspect and update the report: tool call and result records, `originator` and `source` values, reasoning, archive (done 19 December: `docs/formats/codex.md`). Aborted turns and compaction were not in the sessions and stay open, but do not block reading | 🤖 | no open item left that blocks reading |
| 10.1.3 | [x] Scrubbed Codex fixture home, from sandbox sessions only; `base_instructions` and `world_state` text never kept | 🤖 | the leftover check passes |

### Phase 10.2 · Codex adapter (`tether.adapters.codex`)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 10.2.1 | [x] Profiles: `CODEX_HOME` or `~/.codex`, `~/.codex-*`, folders from `config.toml`; `auth.json` and `shell_snapshots/` never opened | 🤖 | fixture profiles found; reading a denied file raises |
| 10.2.2 | [x] List sessions from the rollouts, archived ones marked, names from `session_index.jsonl` | 🤖 | expected metadata matches |
| 10.2.3 | [x] Read a rollout into the UIR: messages, reasoning, tool call pairs, compaction; unknown records kept; a half-written last line ignored | 🤖 | expected UIR matches, including a compacted session |
| 10.2.4 | [x] Surface label from `originator` (FR-SES-18), resume command `codex resume <id>` | 🤖 | desktop and CLI fixtures are labelled |
| 10.2.5 | [x] Skills, MCP servers from `config.toml`, account hint | 🤖 | contract tests pass; no clear secret in any output |
| 10.2.6 | [x] Register the adapter with its tested versions; check the web filters, marks and matrices with two agents | 🤖 | contract suite and API tests pass with Claude and Codex together |

### Phase 10.3 · Release Codex reading

| ID | Task | Owner | Done when |
|---|---|---|---|
| 10.3.1 | [x] AC-1 to AC-5 on a fixture home with Claude and Codex | 🤖 | `make accept` passes |
| 10.3.2 | [x] Compose mount for `~/.codex`, README agent table, quick start | 🤖 | `tests/test_docs.py` passes |
| 10.3.3 | [x] Release (D3) | 🧑 | the version is on PyPI and GHCR |

## Tier 11 · Safety engine

Goal: one way to change files that ends either fully applied or byte for byte as before (SDD 4.3 and 8; FR-SAFE-02 to 08, FR-SES-07). Nothing uses it on real sessions yet.

### Phase 11.1 · Plans, journal, snapshots

| ID | Task | Owner | Done when |
|---|---|---|---|
| 11.1.1 | [x] `tether.domain` plans and operations (`FileAction`, `WritePlan`, `Operation`, guards, verify, preview); `tether.engine` joins the import-linter layers | 🤖 | models round-trip; layer check passes |
| 11.1.2 | [x] Journal over the `operations` table of `history.db` | 🤖 | every status change is tested |
| 11.1.3 | [x] Snapshots with a manifest, private permissions, SQLite backup API, credential files refused (FR-SAFE-09) | 🤖 | snapshot and refusal tests |

### Phase 11.2 · Guards, apply, verify, recover

| ID | Task | Owner | Done when |
|---|---|---|---|
| 11.2.1 | [x] Guards: paths inside allowed roots (symlinks resolved), file hashes, read-only, expired plan; an untested version adds a warning to the plan (D1) | 🤖 | each guard stops a plan before anything is touched |
| 11.2.2 | [x] Live checks for Claude and Codex: process, lock files, a file changed in the last 10 seconds; the container rule (D2) | 🤖 | a running fake agent blocks the write (AC-10) |
| 11.2.3 | [x] Executor: the action kinds, temp file then rename, `fsync`, one write lock for server and CLI | 🤖 | tests per action kind; two writers never run at once |
| 11.2.4 | [x] Verify with the adapter, and roll back on any failure | 🤖 | a failed check restores every file |
| 11.2.5 | [x] Crash recovery at start-up | 🤖 | an `applying` operation is rolled back on the next start |

### Phase 11.3 · Undo, retention, faults

| ID | Task | Owner | Done when |
|---|---|---|---|
| 11.3.1 | [x] Undo from the snapshot, naming files that changed since, with a forced undo | 🤖 | apply then undo leaves identical bytes |
| 11.3.2 | [x] Retention (30 days or 2 GB) and `tether gc` | 🤖 | never deletes a snapshot of an unfinished or failed operation |
| 11.3.3 | [x] `TETHER_FAULT` hook and the fault suite | 🤖 | a crash at every point ends applied or restored |

## Tier 12 · Plans API, CLI and history

Goal: preview, apply and undo, the same in every client (SDD 11.3, 12 and 13.4; NFR-USE-02).

| ID | Task | Owner | Done when |
|---|---|---|---|
| 12.1.1 | [x] `POST /api/plans/{kind}` builds a plan from a registered builder, `GET /api/plans/{id}` reads it; a plan is kept for ten minutes | 🤖 | a plan is previewed over HTTP and nothing is written |
| 12.1.2 | [x] `POST /api/plans/{id}/apply` runs the write as a job on a queue of one; `/api/jobs` reports it | 🤖 | a test plan is applied over HTTP |
| 12.1.3 | [x] `/api/operations`, and undo as a job | 🤖 | apply then undo over HTTP leaves identical bytes |
| 12.1.4 | [x] The error codes (`LIVE_TARGET`, `HASH_CONFLICT`, `PLAN_EXPIRED`, `UNSUPPORTED`, `PATH_NOT_ALLOWED`, ...) and the `TETHER_ENABLE_WRITES` gate; read-only mode refuses every write route | 🤖 | every code has a test, and the route-table test names each write route |
| 12.2.1 | [x] CLI plan prompt shared by every write command: the preview, the question, `--yes`, `--dry-run` (FR-SAFE-07), `--json` | 🤖 | a dry run changes nothing |
| 12.2.2 | [x] `tether history` and `tether undo` (`last` or the start of an id); exit codes 3 (refused) and 4 (conflict) | 🤖 | CLI tests |
| 12.3.1 | [x] The plan preview dialog with diffs and warnings, and a rebuild when the plan went stale | 🤖 | web tests |
| 12.3.2 | [x] The History screen, with Undo and the forced undo | 🤖 | web tests |
| 12.3.3 | [x] The undo toast after each change | 🤖 | web tests |

## Tier 13 · Session writes (Claude Code, Claude Desktop, Codex)

One feature per phase: adapter plan, service, API, CLI, screen. Compaction is a test case in each.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 13.0.1 | [x] Write contract: an unchanged write is byte identical (NFR-REL-01); the records keep their file order and original text | 🤖 | contract tests |
| 13.0.2 | [x] Find out whether Codex lists a new rollout file by itself or needs a row in its database: it needs a row in `threads`, and the desktop app has a list of its own (`docs/formats/codex.md`) | 🧑 | checked on a real Codex; the adapter does what it needs |
| 13.1.1 | [x] Delete to the trash for Claude Code: the transcript, its Desktop pointers and side folders | 🤖 | delete plan tests |
| 13.1.2 | [x] Delete for Codex: the rollout, the index line, and the database row only when the table and the row are there | 🤖 | delete plan tests; the row is unverified on a real Codex |
| 13.1.3 | [x] `tether delete`, restore from History | 🤖 | AC-6 on the fixtures |
| 13.1.4 | [x] Delete button in the viewer with the undo toast | 🤖 | web tests |
| 13.2.1 | [x] Rename: Claude Code appends a `custom-title` record; Codex appends to `session_index.jsonl` and sets the database name when the row has one | 🤖 | rename plan tests |
| 13.2.2 | [x] `tether rename` and Rename in the viewer | 🤖 | CLI and web tests |
| 13.2.3 | [x] Claude Desktop shows the new title: change the title in the pointer file too | 🤖 | the pointer's title changes in the plan and the Desktop listing shows it |
| 13.3.1 | [x] Fork on the source file's own lines, with messages removed and tool outputs shortened; a call and its result go together; token counts | 🤖 | fork tests on Claude and Codex, including a compacted session |
| 13.3.2 | [x] `remove` and `trim_outputs` in the API, `tether fork`, and a Fork button that copies the whole session | 🤖 | API, CLI and web tests |
| 13.3.3 | [x] Pick the messages to remove or shorten in the viewer (Prune…, a box on each message and each tool output); the saving is shown in the plan preview | 🤖 | web tests; the plan has the chosen ids |
| 13.3.4 | [x] Resume a fork in Claude Code and in Codex (AC-7) | 🧑 | both resume without error, the original's hash unchanged |
| 13.4.1 | [x] Edit the text of one message; only that line changes; an assistant message edit warns | 🤖 | edit tests |
| 13.4.2 | [x] `tether edit` and an Edit button on each message | 🤖 | CLI and web tests |

## Tier 14 · MCP and skills writes

| ID | Task | Owner | Done when |
|---|---|---|---|
| 14.1.1 | [x] Surgical JSON and TOML writers that keep every other key, the order and the comments (FR-MCP-07); the engine takes single config files such as `~/.claude.json` | 🤖 | byte comparison tests |
| 14.2.1 | [x] MCP plans: edit, copy with the transport check, delete, switch on and off; secrets masked in the preview | 🤖 | AC-9 over a Claude and a Codex home |
| 14.2.2 | [x] `tether mcp copy`, `delete`, `enable`, `disable`, `edit` | 🤖 | CLI tests |
| 14.2.3 | [x] Buttons and dialogs on the MCP page | 🤖 | web tests |
| 14.2.4 | [ ] Check on a real Claude Code how a switched-off user server is stored. Not needed for 0.2.0: the MCP servers screen is a read-only beta | 🧑 | decided and written in the adapter |
| 14.3.1 | [x] Skill copy as a folder or a link, overwrite when asked, compatibility warnings (FR-SKL-04, FR-SKL-05) | 🤖 | skill plan tests; undo gives back the old folder |
| 14.3.2 | [x] Skill delete (FR-SKL-06) | 🤖 | skill plan tests |
| 14.3.3 | [x] `tether skills copy` and `delete`, and Copy to and Remove on the skills page | 🤖 | CLI and web tests |

## Tier 15 · Accounts

| ID | Task | Owner | Done when |
|---|---|---|---|
| 15.1.1 | [x] Move a Desktop session to another account: the pointer moves, the transcript stays (FR-ACC-04) | 🤖 | account plan tests |
| 15.1.2 | [x] Copy it under a new id, resetting the four pointer fields the SDD lists (FR-ACC-07) | 🤖 | account plan tests |
| 15.1.3 | [x] `tether accounts move` and `copy`, and Other account… in the viewer | 🤖 | CLI and web tests |
| 15.2.1 | [ ] Try move and copy on two real Desktop accounts, and note any pointer field Desktop needs reset | 🧑 | both sessions open in the right account |

## Tier 16 · Transfer between Claude Code and Codex

Needs the tool call records of 10.1.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 16.0 | [x] Run the sandbox sessions with tool calls (10.1.1) and update the format report (10.1.2) | 🧑 | `formats/codex.md` has no `TBV` left for tool calls |
| 16.1.1 | [x] The normaliser (`domain/transfer.py`): the active path as turns, thinking and images left out | 🤖 | round trip tests on the fixtures |
| 16.1.2 | [x] The tool map: Codex's `exec` (the command inside its JavaScript) becomes Claude Code's `Bash`; every other call and result is assistant text (hidden from the screen where the agent allows it, as in Codex), never a user message, and none is written as a Codex tool record because those carry `encrypted_content` only Codex can make | 🤖 | each mapped tool has a test |
| 16.1.3 | [x] The list of what was dropped (FR-SES-11), in the plan's warnings | 🤖 | the report names every dropped item |
| 16.2.1 | [x] Claude Code to Codex through files, as a plan: a new rollout of plain messages with the turn events Codex builds its history from, and a line in `session_index.jsonl`. Checked against Codex 0.179 on 19 December: it lists the file by itself and resumes it with its history (the first version, without the events, opened empty); the desktop app's own screen is not checked | 🤖 | the rollout reads back as the same conversation |
| 16.2.2 | [x] Try Codex's own importer first (ADR-11): `codex --help` (0.179.0) lists none (only `resume`, `fork`, `archive`, `delete`, `migrate-rollouts`), so files are the way | 🤖 | decided |
| 16.3.1 | [x] Codex to Claude Code through files, as a plan: user and assistant records in one chain, a shell call as `Bash` with its result | 🤖 | the transcript reads back as the same conversation |
| 16.4.1 | [x] The `transfer` plan, `tether transfer`, and the "Send to another agent" dialog in place of the disabled button | 🤖 | API, CLI and web tests |
| 16.4.2 | [x] AC-8 on the fixtures: three Claude sessions to Codex, and a Codex session to Claude Code, read back with what was said. Whether each resumes in the real agent and a follow-up uses the context is 18.4.3 | 🤖 | tests/api/test_transfer.py |
| 16.4.3 | [x] Add a shared session from another agent (FR-SHR-04): `import` no longer refuses another agent's package | 🤖 | a Codex package is added to Claude Code |

## Tier 17 · Sharing

SDD 9.5; FR-SHR-01 to 07.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 17.1.1 | [x] The package writer: a zip with the manifest first, the UIR with native records and their file lines, real pictures only | 🤖 | package tests |
| 17.1.2 | [x] Repository info with read-only git, credentials taken out of the remote (FR-SHR-02) | 🤖 | tests on a real repository |
| 17.1.3 | [x] The secret check over text, tool inputs and outputs, the agent's own records, the title and the folder; hidden unless kept (FR-SHR-07) | 🤖 | AC-14: a planted key is in no file of the package |
| 17.1.4 | [x] `GET /api/sessions/{key}/share/check`, `POST /api/sessions/{key}/share`, `tether share` | 🤖 | API and CLI tests |
| 17.2.1 | [x] The package reader with archive checks: size, zip bombs, entry names, links, hashes, manifest first | 🤖 | one test per refusal |
| 17.2.2 | [x] `POST /api/packages`, `GET /api/packages`, `/api/packages/{id}` and `/messages`; `tether open` | 🤖 | opening changes nothing outside the inbox |
| 17.3.1 | [x] Find the local clone: remotes matched without regard to case in session folders and `[sharing] project_roots` | 🤖 | clone tests |
| 17.3.2 | [x] The commit state (same, ahead, behind, diverged, missing) with read-only git and the quoted command to run | 🤖 | no `status`, `fetch` or `checkout` ever runs |
| 17.3.3 | [x] Path rewriting from the sharer's folder to the local one | 🤖 | `/home/dana/api2` is left alone |
| 17.4.1 | [x] The `import` plan: native records back in file order under a new id (FR-SHR-04, same agent) | 🤖 | the records match the original apart from the id and the folder |
| 17.4.2 | [x] Who shared it in `history.db` (`shared_imports`, migration 0003), copied into the index; undo removes both | 🤖 | the label survives an index rebuild |
| 17.4.3 | [x] "Shared by" in the list and viewer, the "Shared with me" filter | 🤖 | web tests |
| 17.4.4 | [x] The share dialog, the Import button and the package screen | 🤖 | web tests |
| 17.4.5 | [x] AC-13 and AC-14 on the fixtures | 🤖 | `tests/api/test_import.py`, `tests/api/test_sharing.py` |
| 17.5.1 | [x] Remove inbox folders 30 days after their last import, in the job that applies snapshot retention (SDD 9.5) | 🤖 | `tether gc` removes an old one and keeps a recent one |
| 17.5.2 | [x] Open a package by dropping the file on the Sessions screen (FR-SHR-03) | 🤖 | web test |
| 17.5.3 | [x] Export (Markdown and UIR JSON) works on an opened package. Search over it is not done: a package is not in the index, and the SDD's "search works unchanged" waits for a reason to index it | 🤖 | API and web tests |
| 17.5.4 | [ ] Share between two real computers, and resume the added session in Claude Code | 🧑 | the manual checklist of 18.4.3 |

## Tier 18 · Release v0.2.0

Staged on `dev` and merged to `main` together with the release, because the sample Compose file on `main` is what people download.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 18.1.1 | [x] Run the current Claude Code and Codex on the sandbox and note their versions: sessions of Claude Code 2.1.317 to 2.1.354 and Codex 0.177.4 to 0.179.0 read without errors, and Codex 0.180.0 lists the sessions Tether.ai makes | 🧑 | versions written down |
| 18.1.2 | [x] Raise `tested_versions` and refresh the fixtures if a format moved | 🤖 | the contract suites pass |
| 18.2.1 | [x] Sample Compose file: the agent folders writable, Claude Desktop's too, so a session can be sent to a Desktop account | 🤖 | the Compose file validates; a write works in the image |
| 18.2.2 | [x] The preview says the process check is not available in a container (D2); a Claude Desktop account gets a caution, not a refusal (decided 22 December 2026) | 🤖 | tests for both messages |
| 18.2.3 | [x] Docker docs say what the live check cannot do | 🤖 | `tests/test_docs.py` passes |
| 18.3.1 | [x] Turn writes on: `TETHER_ENABLE_WRITES` is on by default and `0` switches it off; `--read-only` still stops everything | 🤖 | tests; every write route is still named in the route-table test |
| 18.3.2 | [x] README, quick start, FAQ, SDD and SRS say what v0.2 does | 🤖 | `tests/test_docs.py` passes |
| 18.3.3 | [ ] The website says the same, in a site-only change | 🤖 | the site's checks pass |
| 18.4.1 | [x] AC-6 to AC-10 in `make accept` | 🤖 | `make accept` passes |
| 18.4.2 | [x] AC-13 and AC-14 in `make accept` | 🤖 | `make accept` passes |
| 18.4.3 | [ ] The manual resume checklist with real agents: delete and restore, fork, transfer, import, account move | 🧑 | every line ticked |
| 18.5 | [ ] Release: merge the release pull request | 🧑 | 0.2.0 on PyPI and GHCR |

## Not in v0.2

- **Other agents** (Cursor, OpenCode, Antigravity, Copilot): not needed for v0.2. Reading and writing them is planned in the [v0.3 map](implementation-map-v0-3.md); Copilot has no release yet.
- **R3 features:** handoff transfer, general path remap, bulk actions, sync groups, skill editor, health check, shared history setup.
- **Small fixes from v0.1**, any time: no live badge in Docker (11.2.2 covers the guard), the home folder as a project filter matches nearly every session, plugin skills are not shown, the version warning in Docker, XML tags in titles and messages.
