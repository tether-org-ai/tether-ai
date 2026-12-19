# Implementation map · v0.2

The plan for **v0.2, safe writes** (release R2 of the [SRS](SRS.md), section 12). It follows on from the [v0.1 map](implementation-map.md) and uses its rules: each task is **one commit** on `dev` that ticks its own box here, and each phase ends with **one pull request** from `dev` to `main`, merged with a merge commit once CI is green. Pull request titles are plain text, so release-please does not count the merge as a second change. A release is merged only with the maintainer's go-ahead.

- **Owner:** 🤖 Claude (implementation), 🧑 maintainer (accounts, decisions, manual checks).
- **Detail:** Tiers 9 to 11 are broken into tasks. Tiers 12 to 18 are listed by phase and are broken down when they start.
- **Source of truth:** [SRS](SRS.md) for what, [SDD](SDD.md) for how, [agent formats](formats/README.md) for each agent's files.
- **Order:** [agreed on 17 December 2026](superpowers/specs/2026-12-17-v0-2-order-design.md): Codex reading, then the safety engine, then one write feature at a time.

## Rules for v0.2

- **No write without the engine.** Adapters return plans and never write (ADR-3). No feature that changes agent files starts before Tier 11 is done, with its fault tests.
- **Writes stay off until the release.** Until Tier 18, write routes and commands work only with `TETHER_ENABLE_WRITES=1`. A patch release made from `main` in the meantime then ships nothing half-built.
- **Same-agent edits keep the original lines.** Fork, prune, edit and rename work on the source file's own lines. The UIR is rebuilt into native records only for transfer and import.
- **Compaction is a test case.** Every session write is tested on a compacted session: the chain across the compaction stays whole.
- **Tests never touch real agent folders.** Fixtures are scrubbed sessions from the sandbox folder only.

## Decisions

Made by the maintainer on 17 December 2026.

| # | Question | Decision |
|---|---|---|
| D1 | What happens when an agent is newer than the version Tether.ai was tested on? | **Nothing is blocked.** Tether.ai warns (in the app, in the plan preview and in the CLI) and the user decides. The same when the version cannot be read, as inside Docker (ADR-15, NFR-COMP-01) |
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
| 9.5 | [ ] Add `Acceptance` and `Image` to the required checks on `main` (was 8.4.6 of v0.1) | 🧑 | listed in the ruleset |

## Tier 10 · Codex reading

Goal: Codex sessions, skills, MCP servers and accounts readable like Claude's, on both surfaces. Built from [formats/codex.md](formats/codex.md), shaped like phase 4.2 of the v0.1 map.

### Phase 10.1 · Test sessions, format report and fixtures

On 17 December the maintainer's Codex folder already held sessions from the desktop app and the CLI, but **none with a tool call**. The adapter's tool handling and Tier 16 need them.

| ID | Task | Owner | Done when |
|---|---|---|---|
| 10.1.1 | [ ] 🧑 In `~/tether-sandbox`, run prompts A, B and C of [test-sessions.md](formats/test-sessions.md) in the ChatGPT desktop app (Codex mode) and B in the CLI; archive one | 🧑 | "sessions are ready" |
| 10.1.2 | [ ] Re-inspect and update the report: tool call and result records, `originator` and `source` values, reasoning, aborted turns, archive, compaction | 🤖 | no open item left that blocks reading |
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

- [x] 12.1 `/api/plans`, apply as a job on a queue of one, `/api/operations`, undo, the error codes, the `TETHER_ENABLE_WRITES` gate. Done when a test plan goes through preview, apply and undo over HTTP.
- [x] 12.2 CLI: confirmation, `--yes`, `--dry-run` (FR-SAFE-07), `history`, `undo`, exit codes 3 and 4.
- [x] 12.3 Web: the plan preview dialog with diffs and warnings, the History screen, the undo toast.

## Tier 13 · Session writes (Claude Code, Claude Desktop, Codex)

One feature per phase: adapter plan, service, API, CLI, screen.

- 13.0 Write contract: an unchanged write is byte identical (NFR-REL-01), and UIR records keep their file order and original text. Find out whether Codex lists a new rollout file by itself or needs a row in its database.
- [x] 13.1 Delete to trash and restore (FR-SES-08). Done when AC-6 passes. Done for Claude Code and Codex; Claude Desktop pointers go with the transcript. Codex's database row is removed only when the table and row are there (unverified against a real Codex).
- [x] 13.2 Rename (FR-SES-15). Claude Code appends a `custom-title` record; Codex appends to `session_index.jsonl` and sets the database name when the row has one. Claude Desktop keeps its pointer title.
- [x] 13.3 Fork and prune, with token counts and tool call pairing (FR-SES-09, FR-SES-10). Done when AC-7 passes. API (`remove`, `trim_outputs`), `tether fork` and a Fork button that copies the whole session are done for Claude Code and Codex; a way to pick messages in the viewer, and resuming a fork in the real agents (AC-7), are still to do.
- [x] 13.4 Edit message text (FR-SES-14). API (`edit`), `tether edit` and an Edit button on each message; an assistant message edit warns. Only the one line changes; every other line keeps its bytes.

## Tier 14 · MCP and skills writes

- [x] 14.1 Surgical JSON and TOML writers that keep every other key, the order and the comments (FR-MCP-07).
- [x] 14.2 MCP edit, copy, delete and disable, with the transport check (FR-MCP-04 to 08). Done when AC-9 passes. API (`mcp_edit`, `mcp_copy`, `mcp_delete`, `mcp_enable`), `tether mcp copy|delete|enable|disable|edit` and buttons on the MCP page. AC-9 is a test over a Claude and a Codex home. Claude Code has no switch for user and local servers, so those refuse to switch off; a shared `.mcp.json` server is switched off in the project state.
- [x] 14.3 Skill copy (real copy or symlink), compatibility warnings, delete (FR-SKL-04 to 06). API (`skill_copy`, `skill_delete`), `tether skills copy|delete`, and Copy to and Remove on the skills page. A copy over a skill that is there needs overwrite; a plan may delete a folder and put a copy in its place, and undo gives back the old folder without what the copy brought.

## Tier 15 · Accounts

🧑 needs two Claude Desktop accounts with sandbox sessions.

- [x] 15.1 Move a Desktop session to another account (FR-ACC-04). API `account_move`, `tether accounts move`, and Other account… in the viewer. Tested on the fixture home; not tried against two real Desktop accounts.
- [x] 15.2 Copy it to another account under a new id (FR-ACC-07). API `account_copy`, `tether accounts copy`, the same dialog. The pointer fields reset in a copy are the four the SDD lists; whether Desktop needs others is still to be seen on real accounts.

## Tier 16 · Transfer between Claude Code and Codex

Needs the tool call records of 10.1.

- 16.1 Normaliser and tool maps; the list of what was dropped (FR-SES-11).
- 16.2 Claude Code to Codex: Codex's own importer first, files as the fallback (ADR-11).
- 16.3 Codex to Claude Code.
- 16.4 API, CLI and the transfer dialog. Done when AC-8 passes.

## Tier 17 · Sharing

SDD 9.5; FR-SHR-01 to 07.

- [x] 17.1 Package writer, repository info, secret check. `GET /api/sessions/{key}/share/check`, `POST /api/sessions/{key}/share` and `tether share`. A key planted in a session is listed masked and is in no file of the package once hidden (AC-14 on the backend; the dialog comes with 17.4). The package keeps every native record with its line, so a same-agent import can write them back in order.
- [x] 17.2 Package reader with archive safety checks, read before adding. `POST /api/packages` (the file as the body), `GET /api/packages`, `/api/packages/{id}` and `/messages`. Refused with the reason: a file that is not a zip, over the size limit or expanding like a bomb, an entry outside its folder, a link, a name Tether.ai does not know, a file the manifest does not list or that changed since, and a manifest that does not come first. Opening writes only to the inbox. The viewer screen for it comes with 17.4.
- [x] 17.3 Find the local clone; path rewriting. `GET /api/packages/{id}/clones` looks in the folders sessions ran in, `[sharing] project_roots` and what is next to them, matches remotes without regard to case, and compares the shared commit read-only (same, ahead, behind, diverged, missing), with the command to run when it is missing. `rewrite_paths` swaps the sharer's folder for the local one in the folder field, the messages and the agent's records, and leaves `/home/dana/api2` alone. Used by the import in 17.4.
- [x] 17.4 Add to an agent, the "Shared by" label and filter, share dialog and package screen. Done when AC-13 and AC-14 pass. `POST /api/plans/import` (`tether import`) writes the native records back in file order under a new id in the folder the person picked, with the sharer's folder swapped for it; the package comes from `tether open` or the Import button. Who shared it is kept in `history.db` (`shared_imports`, migration 0003), copied into the index on each scan, shown as "Shared by" in the list and viewer, and filterable with "Shared with me". Undo removes the session and its row. AC-13 and AC-14 are `tests/api/test_import.py` and `tests/api/test_sharing.py`; they run on the fixtures, not two real computers. Another agent's session is refused with the reason until Tier 16.

## Tier 18 · Release v0.2.0

- 18.1 Test against the current agent versions and raise `tested_versions`.
- 18.2 Docker: writable mounts for the agent folders in the sample Compose file, and what the live check cannot do there.
- 18.3 Turn writes on (remove `TETHER_ENABLE_WRITES`); README, docs and SDD say what v0.2 does.
- 18.4 AC-6 to AC-10, AC-13 and AC-14 in `make accept`; the manual resume checklist with real agents (🧑).
- 18.5 🧑 Release.

## Not in v0.2

- **Other agents** (Cursor, OpenCode, Antigravity, Copilot): their read adapters follow in 0.1.x releases and do not block v0.2. Their writes are R3.
- **R3 features:** handoff transfer, general path remap, bulk actions, sync groups, skill editor, health check, shared history setup.
- **Small fixes from v0.1**, any time: no live badge in Docker (11.2.2 covers the guard), the home folder as a project filter matches nearly every session, plugin skills are not shown, the version warning in Docker, XML tags in titles and messages.
