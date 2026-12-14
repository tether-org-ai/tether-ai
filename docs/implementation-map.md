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
| 1.1.2 | [ ] Dev stack: `api`, `web`, `docs`, `tools` services with the code mounted (`docker/compose.dev.yaml`) | 🤖 | `docker compose config` is valid |
| 1.1.3 | [ ] Makefile: `setup`, `dev`, `stop`, `shell`, `check`, `test`, `lint`, `clean`, `help` | 🤖 | `make help` lists the targets |
| 1.1.4 | [ ] Git hooks that run the checks in the `tools` container (`.githooks/`) | 🤖 | a bad commit message is refused |

### Phase 1.2 · Python package

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.2.1 | [ ] `pyproject.toml` (`tether-hub`, `src/tether`, commands `tether` and `tether-hub`), `uv.lock` | 🤖 | `uv sync` works in the dev image |
| 1.2.2 | [ ] Version and CLI entry: `tether --version`, `tether doctor` (stub) | 🤖 | both commands run |
| 1.2.3 | [ ] Tooling: ruff, mypy (strict), pytest with coverage, import-linter layers | 🤖 | `make lint test` pass |
| 1.2.4 | [ ] CI: Python job (Ubuntu and macOS × 3.11 to 3.13), Dependabot for uv | 🤖 | CI green |

### Phase 1.3 · Server skeleton

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.3.1 | [ ] FastAPI app factory with `/api/health` | 🤖 | test passes |
| 1.3.2 | [ ] `tether serve` (Uvicorn, 127.0.0.1:8765, `--reload`, `--no-browser`) | 🤖 | `make dev` serves `/api/health` |

### Phase 1.4 · Web app skeleton

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.4.1 | [ ] Vite + React + TypeScript app in `web/`, pnpm lockfile | 🤖 | `pnpm build` works |
| 1.4.2 | [ ] ESLint, Prettier, Vitest, `tsc --noEmit` | 🤖 | `make lint test` covers the web app |
| 1.4.3 | [ ] Vite proxy to the API; health shown on the page | 🤖 | `make dev` shows "API ok" |
| 1.4.4 | [ ] CI: web job; Dependabot for npm | 🤖 | CI green |

### Phase 1.5 · Packaging

| ID | Task | Owner | Done when |
|---|---|---|---|
| 1.5.1 | [ ] Hatch build hook: the wheel must contain `web/dist` | 🤖 | a wheel without the UI fails to build |
| 1.5.2 | [ ] The server serves the built web app | 🤖 | the wheel serves the page |
| 1.5.3 | [ ] CI: build the wheel and smoke-test it with `uvx` | 🤖 | CI green |
| 1.5.4 | [ ] release-please switches to the Python strategy (version in `pyproject.toml`) | 🤖 | config validated |

## Tier 2 · Foundations

Phases: 2.1 domain models (agents, profiles, sessions, surfaces) · 2.2 UIR models and JSON Schema export · 2.3 settings, `config.toml` and the data folder · 2.4 logging with redaction · 2.5 `history.db` migrations runner.

## Tier 3 · Agent formats and fixtures (🧑 creates the test sessions first)

Phases: 3.1 `tether dev scrub` · 3.2 fixture kit per agent with expected outputs · 3.3 close the TBV items in `docs/formats/`.

## Tier 4 · Read adapters

Phases: 4.1 adapter SDK, registry, version gating, contract test kit · 4.2 Claude (Code transcripts and Desktop pointers) · 4.3 Codex · 4.4 OpenCode · 4.5 Cursor and Cursor CLI · 4.6 Antigravity and Antigravity CLI · 4.7 skills and MCP readers per config file.

## Tier 5 · Index and search

Phases: 5.1 `index.db` schema · 5.2 scanner · 5.3 watcher · 5.4 full-text search and filters · 5.5 benchmarks.

## Tier 6 · API, access control and CLI

Phases: 6.1 single-admin authentication (setup, login, sessions, back-off, `tether admin`) · 6.2 request checks · 6.3 read endpoints and SSE · 6.4 CLI read commands · 6.5 OpenAPI export and the typed web client.

## Tier 7 · Web app

Phases: 7.1 shell, setup and sign-in · 7.2 sessions list and viewer · 7.3 search · 7.4 skills and MCP matrices · 7.5 accounts, history, settings, welcome.

## Tier 8 · Release v0.1

Phases: 8.1 Docker image and Compose file · 8.2 docs site (Starlight) · 8.3 publish jobs (PyPI, GHCR, Pages) · 8.4 acceptance tests AC-1 to AC-5, AC-12, AC-15, AC-16 · 8.5 release (🧑 approves the PyPI publish).
