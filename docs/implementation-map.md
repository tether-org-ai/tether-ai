# Implementation map

The plan for building Tether.ai **v0.1** (the read-only hub). It is the tracker: there is no issue board. Each task is **one commit** on `dev`, and that commit ticks its own box here. Each phase ends with **one pull request** from `dev` to `main`, merged by the maintainer with a merge commit.

- **Owner:** 🤖 Claude (implementation), 🧑 maintainer (accounts, decisions, manual checks).
- **Detail:** the current tier is broken into tasks; later tiers are listed by phase and are broken down when they start.
- **Source of truth:** [SRS](SRS.md) for what, [SDD](SDD.md) for how, [agent formats](formats/README.md) for each agent's files.

## Tier 0 · Repository and infrastructure ✅

Done in pull request #1: documentation, README, community files, CI (commits, lint, links, CodeQL), release-please, GitHub settings.

## Tier 1 · Bootstrap

Goal: a runnable, tested, packaged empty app. `make dev` serves a page; `uvx --from dist/*.whl tether doctor` runs; CI covers Python, the web app and the wheel.

### Phase 1.1 · Dev environment

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.1.1 | [x] Dev image: Node LTS, pnpm, uv, Python 3.12 (`docker/dev.Dockerfile`) | 🤖 | `docker build` succeeds |
| 1.1.2 | [x] Dev stack: `api`, `web`, `docs`, `tools` services with the code mounted (`docker/compose.dev.yaml`) | 🤖 | `docker compose config` is valid |
| 1.1.3 | [x] Makefile: `setup`, `dev`, `stop`, `shell`, `check`, `test`, `lint`, `clean`, `help` | 🤖 | `make help` lists the targets |
| 1.1.4 | [x] Git hooks that run the checks in the `tools` container (`.githooks/`) | 🤖 | a bad commit message is refused |

### Phase 1.2 · Python package

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.2.1 | [x] `pyproject.toml` (`tether-hub`, `src/tether`, commands `tether` and `tether-hub`), `uv.lock` | 🤖 | `uv sync` works in the dev image |
| 1.2.2 | [x] Version and CLI entry: `tether --version`, `tether doctor` (stub) | 🤖 | both commands run |
| 1.2.3 | [x] Tooling: ruff, mypy (strict), pytest with coverage, import-linter layers | 🤖 | `make lint test` pass |
| 1.2.4 | [x] CI: Python job (Ubuntu and macOS × 3.11 to 3.13), Dependabot for uv | 🤖 | CI green |

### Phase 1.3 · Server skeleton

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.3.1 | [x] FastAPI app factory with `/api/health` | 🤖 | test passes |
| 1.3.2 | [x] `tether serve` (Uvicorn, 127.0.0.1:8765, `--reload`, `--no-browser`) | 🤖 | `make dev` serves `/api/health` |

### Phase 1.4 · Web app skeleton

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.4.1 | [x] Vite + React + TypeScript app in `web/`, pnpm lockfile | 🤖 | `pnpm build` works |
| 1.4.2 | [x] ESLint, Prettier, Vitest, `tsc --noEmit` | 🤖 | `make lint test` covers the web app |
| 1.4.3 | [x] Vite proxy to the API; health shown on the page | 🤖 | `make dev` shows "API ok" |
| 1.4.4 | [x] CI: web job; Dependabot for npm | 🤖 | CI green |

### Phase 1.5 · Packaging

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.5.1 | [x] Hatch build hook: the wheel must contain `web/dist` | 🤖 | a wheel without the UI fails to build |
| 1.5.2 | [x] The server serves the built web app | 🤖 | the wheel serves the page |
| 1.5.3 | [x] CI: build the wheel and smoke-test it with `uvx` | 🤖 | CI green |
| 1.5.4 | [x] release-please switches to the Python strategy (version in `pyproject.toml`) | 🤖 | config validated |

## Tier 2 · Foundations

Goal: the types every other part is built on, the settings and data folder, safe logging, and a migrated `history.db`. No agent code yet.

### Phase 2.1 · Domain models (`tether.domain`)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 2.1.1 | [x] Base model, agent ids, surfaces, accounts, profiles, session refs and the stable session key | 🤖 | key is stable and tested |
| 2.1.2 | [x] Session metadata: sources, surfaces used, fingerprint | 🤖 | tests pass |
| 2.1.3 | [x] Skills and MCP servers, secrets masked in JSON, content and spec hashes | 🤖 | no secret value in any JSON output |

### Phase 2.2 · UIR (the neutral session format)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 2.2.1 | [x] UIR 1.0 models: session, messages, blocks, usage, raw records, dropped items | 🤖 | round-trips through JSON |
| 2.2.2 | [x] Active path and tool-call pairing validator | 🤖 | tree and pairing tests pass |
| 2.2.3 | [x] JSON Schema export (`schemas/uir-1.0.json`) checked in CI | 🤖 | CI fails when the schema is stale |

### Phase 2.3 · Settings and data folder

| ID | Task | Owner | Done when |
|---|---|---|---|
| 2.3.1 | [x] Settings: defaults, `config.toml`, `TETHER_*` variables, CLI flags (in that order of precedence) | 🤖 | precedence tests pass |
| 2.3.2 | [x] Data folder layout with private permissions (0700 folders, 0600 files) | 🤖 | permission tests pass |
| 2.3.3 | [x] `tether doctor` reports the settings sources and the data folder | 🤖 | doctor shows them |

### Phase 2.4 · Logging

| ID | Task | Owner | Done when |
|---|---|---|---|
| 2.4.1 | [x] structlog: readable console, JSON file with rotation, request and operation ids | 🤖 | log lines carry ids |
| 2.4.2 | [x] Redaction of secret-looking fields and long values | 🤖 | a token never reaches the log |

### Phase 2.5 · `history.db`

| ID | Task | Owner | Done when |
|---|---|---|---|
| 2.5.1 | [x] Migration runner: numbered SQL files, backup before migrating, one transaction | 🤖 | migrate, re-run and failure tests pass |
| 2.5.2 | [x] First migrations: the operations journal and the admin and sign-in tables | 🤖 | schema matches SDD 8.5 and 11.2 |

## Tier 3 · Agent formats and fixtures (🧑 creates the test sessions first)

> **Scope decision (16 December 2026):** v0.1 ships with Claude only. Tasks 3.2.1, 3.2.2 and 3.3.1 (the other agents' test sessions, fixtures and format reports) and phases 4.3 to 4.8 move to the 0.1.x releases after the v0.1 tag; Claude's are done. They are not blockers for Tier 8.

Goal: real, anonymised agent files in `tests/fixtures/`, so every adapter is built and tested against what the agents really write, with nothing private committed.

### Phase 3.1 · `tether dev scrub`

| ID | Task | Owner | Done when |
|---|---|---|---|
| 3.1.1 | [x] String scrubber: text to same-shape filler, ids hashed consistently, emails and home paths swapped, secrets dropped; identifiers kept | 🤖 | the same input always gives the same output |
| 3.1.2 | [x] JSON and JSONL files: values scrubbed, keys and structure kept | 🤖 | a scrubbed transcript still parses |
| 3.1.3 | [x] SQLite databases: text and JSON columns scrubbed, credential tables emptied, binary columns flagged | 🤖 | a scrubbed copy opens and keeps its schema |
| 3.1.4 | [x] `tether dev scrub <source> <target>`: whole folders, file and folder names too, then a leftover check that refuses to finish if the user name, home path or an email remains | 🤖 | the check passes on a scrubbed copy |

### Phase 3.2 · Fixture kit (🧑 test sessions from `docs/formats/test-sessions.md` first)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 3.2.1 | [ ] 🧑 Create the test sessions in every agent | 🧑 | "sessions are ready" |
| 3.2.2 | [ ] Fixture homes per agent and version under `tests/fixtures/home/`, scrubbed | 🤖 | the leftover check passes |
| 3.2.3 | [x] Test helpers: a temporary home built from the fixtures for every test (`HOME`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `TETHER_HOME`) | 🤖 | tests never see the real home |

### Phase 3.3 · Close the open format questions

| ID | Task | Owner | Done when |
|---|---|---|---|
| 3.3.1 | [ ] Re-inspect the new sessions and update `docs/formats/` (tool calls, forks, archive, CLI vs desktop) | 🤖 | no TBV left that blocks v0.1 |

## Tier 4 · Read adapters

Goal: every agent's sessions, skills, MCP servers and accounts readable through one interface. Read-only. Each adapter is built from its report in `docs/formats/` and tested against scrubbed fixtures.

### Phase 4.1 · Adapter framework

| ID | Task | Owner | Done when |
|---|---|---|---|
| 4.1.1 | [x] Adapter protocol, capabilities, profile discovery and read interfaces (SDD 5.1) | 🤖 | a fake adapter satisfies the protocol |
| 4.1.2 | [x] Registry: entry-point loading, a broken adapter disabled and reported, never fatal | 🤖 | tests with a good and a failing adapter |
| 4.1.3 | [x] Version gating: installed version lookup, untested versions lose `*.write` and warn | 🤖 | tests for older, tested and newer versions |
| 4.1.4 | [x] SDK helpers: streaming JSONL reader with offsets, read-only SQLite opener with table allow-list, front matter | 🤖 | tests incl. a half-written last line |
| 4.1.5 | [x] Credential deny-list: a guard every file read goes through | 🤖 | reading `auth.json` or `.credentials.json` raises |
| 4.1.6 | [x] Contract test kit: the shared read tests every adapter must pass | 🤖 | the fake adapter passes it |

### Phase 4.2 · Claude (Code transcripts and Desktop pointers)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 4.2.1 | [x] Profiles: `~/.claude`, `~/.claude-*`, `CLAUDE_CONFIG_DIR`, Desktop account folders | 🤖 | fixture profiles found |
| 4.2.2 | [x] List sessions: title, folder, times, counts, models, surfaces, account hint | 🤖 | expected metadata matches |
| 4.2.3 | [x] Read a session into the UIR: tree, tool pairs, thinking, images, native records kept | 🤖 | expected UIR matches, round-trips |
| 4.2.4 | [x] Desktop pointers: merge into the transcript's session, archived and deleted | 🤖 | pointer fixtures merge |
| 4.2.5 | [x] Skills, MCP servers (both config files) and accounts | 🤖 | contract tests pass |

### Phases 4.3 to 4.8 (after v0.1: v0.1 ships with Claude only)

4.3 Codex · 4.4 OpenCode · 4.5 Cursor and Cursor CLI · 4.6 Antigravity and Antigravity CLI · 4.7 skills and MCP readers per config file shared between agents · 4.8 Copilot CLI (`~/.copilot`, includes the VS Code agent host sessions; the format is known from `docs/formats/copilot.md`) · 4.9 Copilot Chat in VS Code (lists sessions from the patch log; reads messages once a real chat has been inspected). Each follows the shape of 4.2 and is broken down when it starts (after the fixtures for that agent exist).

## Tier 5 · Index and search

The index is a disposable SQLite cache (`~/.tether/index.db`, SDD 7). `tether.index` holds the schema, the
repository and the search, and imports only the domain. The scanner that joins adapters to the index lives in
`tether.services`.

### Phase 5.1 · `index.db`

| # | Task | Owner | Done when |
|---|---|---|---|
| 5.1.1 | [x] Schema, WAL, and a rebuild when `schema_version` differs | 🤖 | opens, creates, rebuilds a stale file |
| 5.1.2 | [x] Repository: profiles, sessions, skills, MCP entries (secrets masked) | 🤖 | upsert, read and delete round-trip |

### Phase 5.2 · Scanner

| # | Task | Owner | Done when |
|---|---|---|---|
| 5.2.1 | [x] Fingerprint diff: which sessions are new, changed or gone | 🤖 | table-driven tests |
| 5.2.2 | [x] Text extraction for full-text search with the size caps | 🤖 | caps hold, tool output trimmed |
| 5.2.3 | [x] Scan runner: batches of 500 in one transaction, skills and MCP every time | 🤖 | a scan of the Claude fixture fills every table |
| 5.2.4 | [x] A failing adapter or session is reported and skipped, never fatal | 🤖 | scan completes with a failure report |

### Phase 5.3 · Watcher

| # | Task | Owner | Done when |
|---|---|---|---|
| 5.3.1 | [x] Targeted rescans from file changes, debounced | 🤖 | an edited transcript is re-indexed alone |
| 5.3.2 | [x] The live flag, cleared by a timer | 🤖 | flag set then cleared |
| 5.3.3 | [x] Fallback: a full fingerprint scan every 60 s when watching is impossible | 🤖 | fallback runs when the watcher fails |
| 5.3.4 | [x] An `index.changed` event on an in-process event bus | 🤖 | subscribers receive the event |

### Phase 5.4 · Search

| # | Task | Owner | Done when |
|---|---|---|---|
| 5.4.1 | [x] Query parser: words, "phrases", filters (`agent:`, `account:`, `project:`, `after:`) | 🤖 | parser tests |
| 5.4.2 | [x] Run a query: filters as SQL, words as an escaped FTS5 match, best 3 hits per session, snippets | 🤖 | ranking and snippet tests |
| 5.4.3 | [x] Title and path matches merged above the text hits | 🤖 | merge tests |

### Phase 5.5 · Benchmarks

| # | Task | Owner | Done when |
|---|---|---|---|
| 5.5.1 | [x] Synthetic corpus and a search under 500 ms (NFR-PERF) | 🤖 | benchmark passes |

## Tier 6 · API, access control and CLI

Goal: everything the web app and the terminal need to read, over one signed-in API and one command line. Read-only in v0.1; write routes arrive in R2. Built from SDD sections 11 and 12 and SRS 8.3 (FR-AUTH-01 to 07).

### Phase 6.1 · App wiring

| ID | Task | Owner | Done when |
|---|---|---|---|
| 6.1.1 | [x] App state: settings, both databases, registry, scanner, watcher and event bus built once and injected through dependencies (no router touches an adapter or the index directly) | 🤖 | a test app has every service; routers get them only through `Depends` |
| 6.1.2 | [x] Lifespan: open databases, run migrations, load adapters, first scan in a background thread, start the watcher, stop both cleanly | 🤖 | start and stop leave no thread or open connection; the first scan fills the index |
| 6.1.3 | [x] Error model: RFC 9457 `problem+json` with stable codes (SDD 11.5), unknown errors logged and hidden | 🤖 | every error response has `code`, `title`, `status`; a crash shows no traceback |
| 6.1.4 | [x] Read job runner: a pool of four workers for scans, exports and checks, jobs with progress | 🤖 | a job goes queued, running, done; failures are captured |

### Phase 6.2 · Request checks

| ID | Task | Owner | Done when |
|---|---|---|---|
| 6.2.1 | [x] Host allow-list middleware (`127.0.0.1`, `localhost`, `allowed_hosts`) | 🤖 | a rebinding `Host` gets 400 |
| 6.2.2 | [x] Origin check on every state-changing request | 🤖 | a wrong `Origin` gets 403; none passes for non-browser clients |
| 6.2.3 | [x] Trusted proxies: client address and `Secure` from `X-Forwarded-*` only from `trusted_proxies` | 🤖 | spoofed headers from other addresses are ignored |
| 6.2.4 | [x] `--read-only` mode: every plan and apply route answers 403 `READ_ONLY_MODE` | 🤖 | route table test |

### Phase 6.3 · Single-admin authentication

| ID | Task | Owner | Done when |
|---|---|---|---|
| 6.3.1 | [x] Password rules and hashing: Argon2id, 12 to 256 characters, common-password list, rehash on login | 🤖 | policy and rehash tests |
| 6.3.2 | [x] Admin store in `history.db`: one row at most, password change time | 🤖 | a second admin cannot be inserted |
| 6.3.3 | [x] Setup: one-time code printed and logged at start, `POST /api/auth/setup`, `409` afterwards, unattended setup from a password file | 🤖 | no code, no admin; the code dies with the admin |
| 6.3.4 | [x] Sessions: login, logout, cookie flags, idle and absolute expiry, only a hash stored, hourly clean-up | 🤖 | expiry and cookie tests; a copied database cannot sign in |
| 6.3.5 | [x] Back-off: per address and global limits, `429` with `Retry-After`, identical answer and timing for wrong user and wrong password, audit log lines | 🤖 | sixth failure waits; the log never holds a password |
| 6.3.6 | [x] Sign-in guard in front of every `/api` route except health, status, setup, login and logout (default deny, before routing); `/api/openapi.json` behind it, no CDN docs page | 🤖 | a route table test: every other route answers 401 signed out |
| 6.3.7 | [x] Account routes: change username or password, list and end sessions, sign out everywhere | 🤖 | a password change ends all other sessions |
| 6.3.8 | [x] `tether admin show` and `reset-password [--generate]` | 🤖 | after a reset the old password and every session fail (AC-15) |
| 6.3.9 | [x] Open the browser on the setup page when the server starts on this machine and `open_browser` is on | 🤖 | `/setup` opens with no code in its address (the code is printed on the console); a configured admin opens `/` |

### Phase 6.4 · Read endpoints and live events

| ID | Task | Owner | Done when |
|---|---|---|---|
| 6.4.1 | [x] `GET /api/system/status`: version, adapters, agent versions, warnings (untested versions, unreadable formats), index state | 🤖 | schema and fixture tests |
| 6.4.2 | [x] `GET /api/sessions` with filters, sorting and cursor paging; `GET /api/sessions/{key}` | 🤖 | paging is stable while the index changes |
| 6.4.3 | [x] `GET /api/sessions/{key}/messages`: active path, pages of 200, `around=<message_id>` | 🤖 | a long fixture pages correctly and jumps to a message |
| 6.4.4 | [x] `GET /api/sessions/{key}/export`: Markdown and UIR JSON | 🤖 | a round trip of the UIR; Markdown snapshot |
| 6.4.5 | [x] `GET /api/search` over the search module, with problems reported | 🤖 | filter and snippet tests through HTTP |
| 6.4.6 | [x] `GET /api/skills` and `/api/mcp` as matrices per config file, secrets masked, `POST /api/mcp/reveal` one value at a time and logged | 🤖 | no secret in any response except a reveal |
| 6.4.7 | [x] `GET /api/accounts`, `PATCH` label, `GET /api/jobs/{id}` | 🤖 | labels persist in `config.toml` |
| 6.4.8 | [x] `GET /api/events` Server-Sent Events: `index.changed`, `job.*`, `warning`, `watcher.degraded`; the stream ends when its session expires or is ended | 🤖 | an edited transcript produces an event in a client; signing out closes the stream |

### Phase 6.5 · Command line (read)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 6.5.1 | [x] Shared output helpers: `rich` tables, `--json` everywhere, exit codes, key prefixes of 6 or more characters | 🤖 | prefix and exit-code tests |
| 6.5.2 | [x] `tether init`, `doctor` (versions, paths, watcher, unverified formats), `index rebuild` | 🤖 | runs against the fixture home |
| 6.5.3 | [x] `tether list`, `search`, `show`, `export` | 🤖 | same results as the API |
| 6.5.4 | [x] `tether skills list\|show`, `mcp list\|show`, `accounts list\|label` | 🤖 | secrets masked in output |

### Phase 6.6 · Contract with the web app

| ID | Task | Owner | Done when |
|---|---|---|---|
| 6.6.1 | [x] OpenAPI export to `web/openapi.json`, CI fails when it is stale | 🤖 | `tether dev export-openapi --check` |
| 6.6.2 | [x] Typed client generated from it for the web app | 🤖 | the web build uses it and fails on a drifted type |
| 6.6.3 | [x] API security tests: Host, Origin, unauthenticated, brute force, secret masking (part of AC-15) | 🤖 | the suite passes |

## Tier 7 · Web app

Phases: 7.1 shell, setup and sign-in · 7.2 sessions list and viewer · 7.3 search · 7.4 skills and MCP matrices · 7.5 accounts, history, settings, welcome · 7.6 match the UI design. Screens and routes are in SDD 13.2; the stack is in SDD 13.1. The web app reads the API through the typed client (`web/src/api`) and shows only what release 1 can do: read screens, and the account and label changes the API already has. Write screens (prune, fork, transfer, share, delete, history actions) are release 2 and appear only as the empty or disabled states the design shows.

### Phase 7.1 · Shell, setup and sign-in

| # | Task | Owner | Done when |
|---|---|---|---|
| 7.1.1 | [x] Foundations: TanStack Router and Query, Tailwind with the design tokens (light and dark from CSS variables), small accessible components (button, input, dialog, table, tabs, toast), one error type for the API's problem documents | 🤖 | component tests, and the build uses them |
| 7.1.2 | [x] App shell: navigation rail, top bar with the read-only badge and account menu, alert area fed by `/api/system/status`, agent marks from `docs/design/brand/` | 🤖 | shell test with each state of the status |
| 7.1.3 | [x] Sign-in gate and the `/setup` and `/login` screens: the setup code is pre-filled from the `#code=` fragment and removed from the address, a strength meter, the wait time after too many failures, sign out | 🤖 | tests for every state of AC-15's browser steps |
| 7.1.4 | [x] One `EventSource` per tab on `/api/events` that invalidates the affected queries, and shows the "events are not arriving" state | 🤖 | test with a fake event source |

### Phase 7.2 · Sessions list and viewer

| # | Task | Owner | Done when |
|---|---|---|---|
| 7.2.0 | [x] `GET /api/sessions/facets`: the values each filter can take, with counts, for the facet panel (the list's filters were free text with no way to know the values) | 🤖 | API tests that each value filters to its own count |
| 7.2.1 | [x] `/` sessions: facet panel (agent, account, project, date, model), sort, filters kept in the URL, virtualised table with cursor paging | 🤖 | test with 10,000 rows renders a window of them |
| 7.2.2 | [x] `/sessions/$key` viewer: header, resume command with a copy button, virtualised timeline of the active path, Markdown text, collapsed tool calls and thinking, "N other branches" marker | 🤖 | tests for each block type |
| 7.2.3 | [x] Export (Markdown, UIR) from the viewer, deep links `?m=<message id>` that scroll to and highlight a message | 🤖 | test opens a deep link at the message |

### Phase 7.3 · Search

| # | Task | Owner | Done when |
|---|---|---|---|
| 7.3.0 | [x] The search response says how the query was read (`query`: words, phrases and the `agent:`, `account:`, `project:`, `after:` filters), so the screen can show filters as chips and rebuild the query without one | 🤖 | API tests for a query with every kind of part, with none, and with a bad filter |
| 7.3.1 | [x] `/search?q=` results grouped by session with highlighted snippets, filter chips for the query's filters, the query's ignored parts shown | 🤖 | test with a phrase result |
| 7.3.2 | [x] Global search box in the top bar and the `Ctrl/⌘ K` command palette (screens, then sessions) | 🤖 | keyboard test |

### Phase 7.4 · Skills and MCP

| # | Task | Owner | Done when |
|---|---|---|---|
| 7.4.1 | [x] `/skills` matrix with same, differs and absent cells (icons as well as colour) and `/skills/$name` with the rendered `SKILL.md` and file tree | 🤖 | test of the three states |
| 7.4.2 | [x] `/mcp` matrix and `/mcp/$name` detail (Form and JSON views, read-only), secrets masked, one reveal at a time that hides again | 🤖 | test: no clear value in the page until asked |

### Phase 7.5 · Accounts, settings, welcome

| # | Task | Owner | Done when |
|---|---|---|---|
| 7.5.1 | [x] `/accounts` one card per profile with its label editable in place | 🤖 | test saves a label |
| 7.5.2 | [x] `/settings` with the Account tab (username, password change, active sessions, end one, sign out everywhere) and the paths and profiles shown read-only | 🤖 | tests of each account action |
| 7.5.3 | [x] `/welcome` first run (agents found, profiles, labels, warnings) and `/history` with its release 1 empty state | 🤖 | tests of both |
| 7.5.4 | [x] Accessibility: every screen reachable by keyboard, focus kept in dialogs, an `axe` check on each screen | 🤖 | `axe` finds no violation |

### Phase 7.6 · Match the UI design

The screens are rebuilt to look exactly like the boards of `docs/design/ui-design.html`, at the same size (1440 px wide boards, pixel values, not a different scale), with the same colours, IBM Plex type and spacing. The plan and the decisions behind it (light theme only; release 2 controls shown disabled; Settings in the account menu; three small API additions) are in `docs/superpowers/plans/2026-12-16-ui-design-parity.md`. `pnpm --dir web test:parity` renders each board and the matching screen, with the boards' demo data, and fails when more than a set share of pixels differs.

| # | Task | Owner | Done when |
|---|---|---|---|
| 7.6.1 | [x] Parity suite: unpack the design into boards, render each board and its screen at the board's size with the boards' demo data, compare the images | 🤖 | the suite runs and prints the mismatch of all 8 screens |
| 7.6.2 | [x] API: each session's first message (`preview`), the `role:` search filter, the index's `last_change` | 🤖 | API tests for each |
| 7.6.3 | [x] Design tokens, IBM Plex fonts bundled (no request to Google), type roles, shapes; the dark theme is removed | 🤖 | token test; the build has no request to a font host |
| 7.6.4 | [x] Base components (button, badge, chip, table, tabs, field, dialog, banner, panel) and the shell (dark rail with agents and index state, top bar, page head) | 🤖 | shell tests; `axe` finds no violation |
| 7.6.5 | [x] `/` sessions to the design | 🤖 | tests; parity within budget |
| 7.6.6 | [x] `/sessions/$key` viewer to the design | 🤖 | tests; parity within budget |
| 7.6.7 | [x] `/search` to the design, with the "who said it" filter | 🤖 | tests; parity within budget |
| 7.6.8 | [x] `/skills` and `/mcp` matrices with their detail beside the matrix | 🤖 | tests; parity within budget |
| 7.6.9 | [x] `/accounts` rows grouped by agent | 🤖 | tests; parity within budget |
| 7.6.10 | [x] `/history` to the design | 🤖 | tests; parity within budget |
| 7.6.11 | [x] `/welcome` first run, `/login` and `/setup` in the first-run style | 🤖 | tests; parity within budget |
| 7.6.12 | [x] Settings, command palette, menus and toasts in the design's style; SDD 13.2 and 13.6 updated | 🤖 | all web checks and the parity suite pass |

## Tier 8 · Release v0.1

v0.1 ships with the Claude adapter only (scope decision of 16 December 2026, SDD 20.1). Its acceptance tests run against the Claude fixture home.

Plan: [`docs/superpowers/plans/2026-12-16-tier-8-release-v0-1.md`](superpowers/plans/2026-12-16-tier-8-release-v0-1.md). AC-16 (the other agents) moves to 0.1.x with them. `publish.yml` is a top-level workflow dispatched by `release.yml`, because PyPI does not accept a reusable workflow as a trusted publisher and a release made with `GITHUB_TOKEN` starts no other workflow.

### Phase 8.0 · Clear the ground

| ID | Task | Owner | Done when |
|---|---|---|---|
| 8.0.1 | [x] Fixtures follow the platform's Claude Desktop layout, so the macOS job is green | 🤖 | `test_fixture_home_puts_claude_desktop_where_the_platform_keeps_it`; the macOS job passes |

### Phase 8.1 · Docker image and Compose file

| ID | Task | Owner | Done when |
|---|---|---|---|
| 8.1.1 | [x] `TETHER_HOME_MAP`: folders read inside a container are shown with host paths | 🤖 | settings and API tests |
| 8.1.2 | [x] `docker/Dockerfile` (installs the wheel), `docker/compose.yaml` (sample), `scripts/smoke_test_image.sh` | 🤖 | `make image-test` prints "image smoke test passed" |

### Phase 8.2 · Docs site (Starlight)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 8.2.1 | [x] `site/` (Astro, Starlight, mermaid, links validator) and `sync-docs.mjs` | 🤖 | `pnpm --dir site test` and `pnpm --dir site build` pass; a broken link fails the build |
| 8.2.2 | [x] `docs/quick-start.md`, `docs/faq.md`, `docs/adapter-guide.md` (draft) | 🤖 | every `tether` command in them exists (`tests/test_docs.py`) |
| 8.2.3 | [x] `docs.yml` and the shared `build-site` action | 🤖 | workflow contract tests and actionlint pass |

### Phase 8.3 · Publish jobs (PyPI, GHCR, Pages)

| ID | Task | Owner | Done when |
|---|---|---|---|
| 8.3.1 | [x] `scripts/check_release_tag.py`: tag, `pyproject.toml`, `uv.lock` and branch must agree | 🤖 | `tests/test_check_release_tag.py` |
| 8.3.2 | [x] `publish.yml`: build, then PyPI (your approval), then image and site; `dry_run` input | 🤖 | contract tests and actionlint pass |
| 8.3.3 | [ ] `release.yml` dispatches `publish.yml`; release-please bumps `uv.lock`; docs name `publish.yml` | 🤖 | contract tests; release PR #4 diff shows `uv.lock` at 0.1.0 |

### Phase 8.4 · Acceptance tests

| ID | Task | Owner | Done when |
|---|---|---|---|
| 8.4.1 | [x] Acceptance harness (`scripts/accept.sh`, `web/accept/`) and AC-1 | 🤖 | `make accept` passes AC-1 |
| 8.4.2 | [x] AC-2 search, AC-3 export, AC-4 matrices | 🤖 | `make accept` |
| 8.4.3 | [x] AC-5 nothing written to agent folders, AC-15 sign-in rules | 🤖 | `make accept`; `hash-tree` tests |
| 8.4.4 | [x] AC-12 the same listing through Docker Compose | 🤖 | `make accept-compose` |
| 8.4.5 | [x] CI jobs `Acceptance`, `Image` and the macOS wheel smoke | 🤖 | jobs green on the phase PR |
| 8.4.6 | [ ] Add `Acceptance` and `Image` to the `main` ruleset's required checks | 🧑 | listed in the ruleset |

### Phase 8.5 · Release

| ID | Task | Owner | Done when |
|---|---|---|---|
| 8.5.1 | [x] README, SRS (srs-change), classifier and map say v0.1 is Claude only | 🤖 | `test_the_readme_marks_only_claude_as_read_in_v0_1` |
| 8.5.2 | [ ] README screenshots from the fixture home (optional) | 🤖 | five PNGs under 300 KB, fixture data only |
| 8.5.3 | [ ] Dry run of `publish.yml` on `main` | 🤖 | every job green, `pypi` skipped, nothing pushed or deployed |
| 8.5.4 | [ ] Release: merge the release PR, approve the `pypi` deployment, make the GHCR package public | 🧑 | `tether-hub` 0.1.0 on PyPI |
| 8.5.5 | [ ] Clean-machine checks, sync `dev` with `main`, tick the map and roadmap | 🤖 | `uvx tether-hub --version` prints 0.1.0; compose starts; the site shows 0.1.0 |
