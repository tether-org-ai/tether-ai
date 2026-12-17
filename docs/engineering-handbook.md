# Tether.ai Engineering Handbook

<p align="center">
  <img src="design/brand/logo/svg/tether-mark.svg" alt="Tether.ai logo" width="120">
</p>

<p align="center">
  <b>How Tether.ai is built, shipped, documented and run as a real open-source project.</b><br>
  <sub>A blueprint and a learning guide · Dec 10, 2026 · companion to the <a href="SRS.md">SRS</a> (what we build) and the <a href="SDD.md">SDD</a> (how the code works)</sub>
</p>

---

> [!NOTE]
> **How to read this handbook.** Each chapter has three parts: **the decision** (what we do), **the why** (the reasoning, so you can defend it in a review), and a **🎓 lesson** box (the general engineering idea you can reuse on any project). Skim the diagrams first, then come back to the details when you build that part.

<details>
<summary><b>Table of contents</b></summary>

1. [The big picture](#1-the-big-picture)
2. [Naming: brand vs identifiers](#2-naming-brand-vs-identifiers)
3. [Repository layout](#3-repository-layout)
4. [Application architecture](#4-application-architecture)
5. [Tech stack and why](#5-tech-stack-and-why)
6. [Local development (Docker dev stack)](#6-local-development-docker-dev-stack)
7. [Packaging and the `uvx` install](#7-packaging-and-the-uvx-install)
8. [Docker image and one-command setup](#8-docker-image-and-one-command-setup)
9. [CI/CD with GitHub Actions](#9-cicd-with-github-actions)
10. [Versions, tags and releases](#10-versions-tags-and-releases)
11. [Documentation website (Astro + Starlight)](#11-documentation-website-astro--starlight)
12. [Project management: branches, the map, tags and releases](#12-project-management-branches-the-map-tags-and-releases)
13. [Quality, security and supply chain](#13-quality-security-and-supply-chain)
14. [Automation toolbox](#14-automation-toolbox)
15. [AI-assisted development: MCP servers and skills](#15-ai-assisted-development-mcp-servers-and-skills)
16. [Your learning roadmap](#16-your-learning-roadmap)
17. [Checklists](#17-checklists)
18. [Glossary and references](#18-glossary-and-references)

</details>

---

## 1. The big picture

Tether.ai is two things at once:

1. **A product** that runs on a user's machine: one Python process that serves a web app, reads every coding agent's files, and writes them back safely.
2. **A project** that lives in one GitHub repository, [`tether-org-ai/tether-ai`](https://github.com/tether-org-ai/tether-ai): the code, the docs, the website, the automation, and three places where users get it (PyPI, GitHub Container Registry, the docs website).

**One release ships everything.** When a release is cut, the same workflow publishes the wheel, the Docker image and the website, all built from the same tagged commit. The website therefore always describes the version users can install, never unreleased work.

This diagram shows both, and how a commit travels from your laptop to a user.

```mermaid
flowchart LR
  subgraph DEV["👩‍💻 Your machine"]
    code["Code + docs + site<br/>(one repo)"]
    hooks["pre-commit hooks<br/>ruff · gitleaks · eslint"]
    ai["Claude Code / Codex<br/>+ MCP servers + skills"]
  end

  subgraph GH["🐙 GitHub · tether-org-ai/tether-ai"]
    repo[("dev → main")]
    pr["Pull request<br/>dev → main"]
    subgraph ACT["⚙️ GitHub Actions"]
      ci["ci.yml<br/>lint · test · build · docs check"]
      rel["release.yml<br/>release-please"]
      pub["publish.yml<br/>wheel · image · website"]
      night["nightly.yml<br/>perf · e2e macOS · audit"]
    end
    pages["GitHub Pages<br/>docs website"]
    ghcr["GHCR<br/>Docker image"]
    ghrel["GitHub Releases<br/>notes · wheel · SBOM"]
  end

  pypi["📦 PyPI<br/>tether-hub"]

  subgraph USER["🧑 A user"]
    uvx["uvx tether-hub"]
    compose["docker compose up -d"]
    browser["Browser<br/>localhost:8765"]
    read["Reads the docs"]
  end

  code --> hooks --> pr --> ci
  ai -.helps.-> code
  pr -->|merge| repo
  repo --> rel -->|tag vX.Y.Z| pub
  repo --> night
  pub --> pypi
  pub --> ghcr
  pub --> ghrel
  pub --> pages
  pypi --> uvx --> browser
  ghcr --> compose --> browser
  pages --> read
```

**The three release channels and who they are for** (all three move together, one version at a time):

| Channel | Command | For whom | Built by |
|---|---|---|---|
| PyPI wheel | `uvx tether-hub` | Developers on their own laptop (the main path) | `publish.yml` → `uv build` → trusted publishing |
| Docker image | `docker compose up -d` | Homelab and dev servers, people who don't want Python | `publish.yml` → `docker buildx` → GHCR |
| Docs website | open the URL | Everyone, before and after installing | `publish.yml` → Astro Starlight → GitHub Pages |

> [!TIP]
> **🎓 Lesson: one source, many outputs.** Everything users receive is *built* from the repository by automation. Nobody uploads a wheel or an image from a laptop. If a release is wrong, you fix the source and release again; you never patch the artifact by hand. This is what "reproducible" means in practice.

---

## 2. Naming: brand vs identifiers

The product is called **Tether.ai**. That is the *brand*: it goes in titles, the logo, the README and the UI. Code, packages and paths need *identifiers*, and those follow stricter rules than a brand name.

| Where | Name | Rule that decides it |
|---|---|---|
| Brand, UI text, docs titles | **Tether.ai** | Free choice |
| GitHub organization | `tether-org-ai` | Already created; `tether-ai` was taken by another account |
| GitHub repository | `tether-org-ai/tether-ai` | Already created; one repo for the app, the docs and the website |
| Website address | `https://tether-org-ai.github.io/tether-ai/` | GitHub Pages serves a project site at `<org>.github.io/<repo>/`. A custom domain later removes the `/tether-ai/` part |
| PyPI distribution | `tether-hub` | `tether-ai` is taken on PyPI by another project, and PyPI refuses new names that differ from an existing one only by separators (so `tetherai` is out too). Lowercase, as tools print it |
| Python import package | `tether` | PEP 8: module names are short and all lowercase; a dot is not allowed in an import name |
| Command | `tether` (alias `tether-hub`) | Linux and macOS commands are case-sensitive; users expect lowercase. The alias makes `uvx tether-hub` work, because `uvx` runs the command with the same name as the package |
| Data folder | `~/.tether/` | Lowercase hidden folders are the convention (`~/.claude`, `~/.codex`) |
| Environment variables | `TETHER_HOME`, `TETHER_ADMIN_USERNAME`… | Environment variables are uppercase by convention |
| Docker image | `ghcr.io/tether-org-ai/tether-ai` | **Required:** image references must be lowercase. `ghcr.io/tether-org-ai/Tether-ai` is rejected by Docker |
| Package file | `.tether` | Extensions are lowercase by convention |

> [!NOTE]
> The SRS, the SDD and this handbook all follow this table: "Tether.ai" in prose, lowercase identifiers in commands, paths and code. Keep it that way in new docs and code.

> [!TIP]
> **🎓 Lesson: brand ≠ identifier.** Marketing names change; identifiers are forever (renaming a PyPI package or a data folder breaks every user). Pick boring, lowercase, ASCII identifiers once, and keep the brand free to evolve.

---

## 3. Repository layout

Tether.ai is a **monorepo**: one repository holds the Python backend, the React app, the docs, the website, the Docker files and the automation. One pull request can change the API, the screen that uses it and the page that documents it, and CI tests them together. One release then ships all of them at the same version.

```text
tether-ai/
├── pyproject.toml            # Python package: deps, entry points, tool config (ruff, mypy, pytest)
├── uv.lock                   # exact Python dependency versions (committed)
├── hatch_build.py            # build hook: refuses to build a wheel without the web app inside
├── Makefile                  # short names for common commands: make dev, make test, make docs
├── .python-version           # 3.12 for development; the package supports 3.11+
├── .githooks/                # pre-commit + commit-msg hooks that run the checks in the dev container
│
├── src/tether/               # the Python package (see SDD section 3)
│   ├── domain/  adapters/  engine/  index/  services/  transfer/
│   ├── api/  cli/  infra/
│   └── web/dist/             # built SPA, copied here at build time (git-ignored)
│
├── web/                      # React + Vite + TypeScript app (the UI)
│   ├── package.json  pnpm-lock.yaml
│   ├── src/{routes,features,components,api,lib}/
│   └── e2e/                  # Playwright tests
│
├── site/                     # Astro + Starlight documentation website
│   ├── astro.config.mjs      # site + base path, sidebar, plugins
│   ├── scripts/sync-docs.mjs # copies ../docs into src/content/docs before each build
│   ├── src/content/docs/     # generated from ../docs (git-ignored)
│   ├── src/pages/index.astro # landing page (not a doc)
│   └── src/styles/           # theme, brand colours from docs/design/brand/tokens.json
│
├── docs/                     # ✍️ the ONLY place docs are written (Markdown)
│   ├── index.md              # docs home page
│   ├── getting-started/  guides/  concepts/
│   ├── reference/            # includes generated files: openapi.json, cli.md, uir-1.0.json
│   ├── contributing/         # dev setup, adapter guide, release guide
│   ├── project/              # SRS, SDD, this handbook, the implementation map
│   ├── adr/                  # one file per architecture decision
│   └── design/               # UI design, screens, brand (logo, tokens.json)
│
├── schemas/uir-1.0.json      # exported JSON Schema of the UIR (also copied to docs/reference/)
├── tests/                    # unit/ contract/ integration/ fault/ perf/ fixtures/
├── docker/                   # Dockerfile + compose.yaml (users) · dev.Dockerfile + compose.dev.yaml (development)
│
├── .github/
│   ├── workflows/            # ci, release (also deploys the site), docs, nightly, codeql, scorecard
│   ├── PULL_REQUEST_TEMPLATE.md  # phase PR body
│   ├── dependabot.yml        # updates aimed at the dev branch
│   └── release-please-config.json  .release-please-manifest.json
│
├── .claude/                  # Claude Code: project skills, settings, hooks
├── .mcp.json                 # MCP servers the whole team shares
├── CLAUDE.md  AGENTS.md      # instructions for AI coding agents
├── .pre-commit-config.yaml
├── README.md  CONTRIBUTING.md  CODE_OF_CONDUCT.md  SECURITY.md
├── LICENSE  THIRD_PARTY_NOTICES  CHANGELOG.md   # CHANGELOG is written by release-please
└── .editorconfig  .gitignore  .gitattributes
```

| Folder | Language | Built by | Ships to |
|---|---|---|---|
| `src/tether/` | Python | `uv build` | PyPI wheel, Docker image |
| `web/` | TypeScript | `pnpm build` (Vite) | inside the wheel (`src/tether/web/dist`) |
| `site/` + `docs/` | Markdown, Astro | `pnpm build` (Astro) | GitHub Pages, at each release |
| `docker/` | Dockerfile | `docker buildx` | GHCR |

> [!TIP]
> **🎓 Lesson: one source of truth per thing.** Docs are written in `docs/` only; the website *copies* them at build time. Versions are written in one place (section 10). Dependency versions live in lock files. When the same fact lives in two places, they drift apart, and one of them becomes a bug.

---

## 4. Application architecture

The SDD is the detailed design. This chapter is the map you keep in your head while coding.

### 4.1 Layers

```mermaid
flowchart TB
  subgraph Clients
    SPA["React app<br/>(TanStack Router + Query)"]
    CLI["CLI<br/>(Typer)"]
  end
  subgraph Server["One Python process (Uvicorn + FastAPI)"]
    API["API layer<br/>auth · routing · jobs · SSE events"]
    SVC["Services<br/>sessions · transfer · sharing · skills · mcp · accounts · history"]
    subgraph Core
      ADP["Adapters (plug-ins)<br/>claude · codex · opencode · cursor · …"]
      ENG["Write engine<br/>guard · snapshot · apply · verify · journal"]
      IDX["Index<br/>scanner · watcher · FTS5 search"]
    end
    DOM["Domain models (Pydantic)<br/>UIR · Profile · Plan · Operation"]
  end
  subgraph Disk
    AG[("Agent folders<br/>~/.claude · ~/.codex · …")]
    TH[("~/.tether<br/>index.db · history.db · snapshots")]
  end
  SPA -->|HTTP + SSE| API
  CLI -->|in-process call| SVC
  API --> SVC
  SVC --> ADP & ENG & IDX
  ADP -->|read only| AG
  IDX -->|read only| AG
  IDX --> TH
  ENG -->|the ONLY writer| AG
  ENG --> TH
  ADP & ENG & IDX & SVC -.use.-> DOM
```

**Three rules hold the design together:**

| Rule | What it means in code | Enforced by |
|---|---|---|
| Dependencies point inward | `api` → `services` → `adapters/engine/index` → `domain`. Never the other way | `import-linter` in CI |
| Read freely, write through one door | Only `engine/` opens agent files for writing | Code review + a contract test that checks plans |
| Plan, then apply | Every change is a `WritePlan` the user previews, then the engine runs it | API shape: `POST /plans/{kind}` then `POST /plans/{id}/apply` |

> [!TIP]
> **🎓 Lesson: ports and adapters (hexagonal architecture).** The core (services, engine, domain) knows nothing about Claude or Codex file formats. Each agent is an *adapter* behind one interface. Adding an agent means adding one folder, with no change to the core. You will meet this pattern again in payment providers, storage backends and notification channels.

### 4.2 One request, end to end: "Send this session to Codex"

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant W as Web app
  participant A as API
  participant T as TransferService
  participant CC as Claude Code adapter
  participant CX as Codex adapter
  participant E as Write engine
  participant I as Index (watcher)

  U->>W: Click "Send to another agent" → Codex
  W->>A: POST /api/plans/transfer
  A->>T: build_plan(request)
  T->>CC: read_session(ref) → UIR
  T->>T: normalise (tool map, drop signed thinking)
  T->>CX: plan_write_session(UIR) → WritePlan
  A-->>W: plan id + preview + dropped items
  U->>W: Review, click "Send to Codex"
  W->>A: POST /api/plans/{id}/apply
  A->>E: run(plan) as a background job
  E->>E: guard → snapshot → atomic write → verify → journal
  A-->>W: SSE job.progress … job.done
  I-->>W: SSE index.changed (new session appears)
  W-->>U: "Sent. Resume with codex resume 4b81e2d0" + Undo
```

### 4.3 The life of a write operation

```mermaid
stateDiagram-v2
  [*] --> Planned: POST /plans/{kind}
  Planned --> Expired: older than 10 min
  Planned --> Blocked: guard fails (agent running, file changed, read-only)
  Planned --> Applying: POST /plans/{id}/apply
  Applying --> Applied: verify OK
  Applying --> RolledBack: error or verify failed → restore snapshot
  Applying --> RolledBack: crash → recovered at next start-up
  Applied --> Undone: Undo (snapshot still kept)
  Blocked --> [*]
  Expired --> [*]
  RolledBack --> [*]
  Undone --> [*]
  Applied --> [*]: snapshot deleted after 30 days
```

> [!TIP]
> **🎓 Lesson: design for failure first.** The engine's job is not "write the file"; it is "leave the disk either fully changed or exactly as before, even if the power goes out mid-write". Temporary file + `fsync` + atomic rename + snapshot + journal is the standard recipe. Databases, package managers and editors all use variations of it.

### 4.4 Where data lives

| Store | Content | Can it be deleted? | Why separate |
|---|---|---|---|
| Agent folders | The real sessions, skills, MCP configs | Never by accident: only through plans | They belong to the agents, not to us |
| `~/.tether/index.db` | Search index, metadata cache | Yes, rebuilt automatically | A cache can change schema freely |
| `~/.tether/history.db` | Journal of operations, sharing provenance | No | It is the only record of what we changed |
| `~/.tether/snapshots/` | Copies of files before each write | After 30 days or 2 GB | Makes every change undoable |
| `~/.tether/config.toml` | User settings, profile labels | User's choice | Human-editable |

---

## 5. Tech stack and why

| Concern | Choice | Why this one | 🎓 What you'll learn |
|---|---|---|---|
| Language (backend) | Python 3.11+ | `uvx` install, SQLite built in, many contributors | Typing, packaging, async |
| Dev environment | **Docker Compose dev stack** (`docker/compose.dev.yaml`) | The app runs in containers with the code mounted and live reload; nothing to install but Docker | Containers, bind mounts, volumes |
| Package manager | **uv** | One fast tool for venvs, locking, building, running and `uvx` | Lock files, reproducible envs |
| Web framework | FastAPI + Uvicorn | Typed routes, automatic OpenAPI | REST design, dependency injection |
| Models | Pydantic v2 | Validation and JSON Schema from the same class | Schema-first thinking |
| CLI | Typer + Rich | Same functions as the API; nice terminal output | CLI UX, exit codes |
| Database | SQLite (WAL) + FTS5 | Zero setup, fast full-text search | SQL, indexes, transactions |
| File watching | `watchfiles` | Rust-backed, cross-platform | Event debouncing |
| Front end | React 19 + TypeScript + Vite | Large ecosystem, fast builds | Components, strict typing |
| Routing / data | TanStack Router + Query | Typed URLs; server cache with invalidation | Server state vs UI state |
| UI kit | shadcn/ui (Radix + Tailwind) | Accessible components that live in our repo | Accessibility, design tokens |
| API client | `openapi-typescript` | Front-end types generated from the backend | Contract-first APIs |
| Tests | pytest, Hypothesis, Vitest, Playwright | Unit → property → end-to-end | The test pyramid |
| Docs site | Astro + Starlight | Markdown in, fast static site out, search built in | Static site generation |
| Container | Docker multi-stage, Compose | Small image, one-command run | Images, layers, volumes, UIDs |
| CI/CD | GitHub Actions | Next to the code, free for open source | Pipelines, caching, OIDC |
| Releases | release-please | Version + changelog from commit messages | Semantic versioning |

> [!TIP]
> **🎓 Lesson: "boring technology" is a feature.** Every tool here is well documented and widely used. When you're stuck at 11 pm, someone has already asked your question. Save novelty for the part that makes the product special: the adapters and the safe write engine.

---

## 6. Local development (Docker dev stack)

We develop with the app **running in containers**: the codebase is mounted into them, and every change on disk reloads the running app. Python and Node are **not** installed on your machine; it only needs Docker, `make`, git and an editor.

### 6.1 What runs where

```mermaid
flowchart LR
  subgraph HOST["💻 Your machine (host)"]
    ED["Any editor"]
    SRC[("tether-ai checkout")]
    MK["make · git · gh"]
    AG[("Real agent folders<br/>~/.claude · ~/.codex · …")]
  end
  subgraph STACK["🐳 docker compose -f docker/compose.dev.yaml"]
    API["api<br/>tether serve --reload<br/>:8765"]
    WEB["web<br/>Vite dev server + HMR<br/>:5173"]
    DOCS["docs (optional)<br/>Astro dev<br/>:4321"]
    TOOLS["tools (one-off runs)<br/>pytest · ruff · mypy · pnpm · pre-commit"]
  end
  ED -->|edit files| SRC
  SRC -.bind mount /app.-> API & WEB & DOCS & TOOLS
  AG -.read-only mount /host-home.-> API
  MK -->|make dev / make test| STACK
  WEB -->|proxy /api| API
```

| Service | Runs | Live reload | Port (host, 127.0.0.1 only) |
|---|---|---|---|
| `api` | `tether serve --reload` on the fixture home | Uvicorn restarts when a `.py` file changes | 8765 |
| `web` | `pnpm dev` (Vite) | Hot module replacement: the page updates without a reload | 5173 |
| `docs` | `pnpm --dir site dev` (Astro), started with `make docs` | Pages update on save | 4321 |
| `tools` | Nothing by default; used for one-off commands (`make test`, `make lint`…) | — | — |

All four use **one image**, `docker/dev.Dockerfile`: Node LTS, pnpm, git, uv, and Python 3.12 installed by uv. Each service only runs a different command. (Playwright's browser and its system libraries join the image when the end-to-end tests start, in the web app tier.)

### 6.2 The files

```dockerfile
# docker/dev.Dockerfile (sketch)
FROM node:24-bookworm                                   # Node LTS, npm, corepack, git, make
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/  # pinned; Dependabot bumps it
ARG UID=1000 GID=1000
RUN groupmod -o -g $GID node && usermod -o -u $UID node \
 && mkdir -p /venv /app/web/node_modules /app/site/node_modules \
 && chown -R node:node /venv /app && corepack enable
USER node
ENV UV_PYTHON=3.12 UV_PYTHON_PREFERENCE=only-managed \
    UV_PROJECT_ENVIRONMENT=/venv UV_LINK_MODE=copy      # the venv lives outside the mounted repo
RUN uv python install 3.12                              # Python comes from uv, not from apt
WORKDIR /app
```

```yaml
# docker/compose.dev.yaml (sketch)
name: tether-dev
x-dev: &dev
  build: { context: .., dockerfile: docker/dev.Dockerfile,
           args: { UID: "${TETHER_UID:-1000}", GID: "${TETHER_GID:-1000}" } }
  volumes:
    - ..:/app                                  # the codebase: edits on the host appear instantly
    - venv:/venv                               # Python deps stay in the container
    - web-modules:/app/web/node_modules        # node_modules stay in the container
    - site-modules:/app/site/node_modules
  environment:
    TETHER_DEV_HOME: /app/tests/fixtures/home  # default: fixtures, never your real data

services:
  api:
    <<: *dev
    command: sh -c "uv sync --frozen && uv run tether serve --reload --host 0.0.0.0 --no-browser"
    ports: ["127.0.0.1:8765:8765"]
    volumes:                                   # (repeats the shared mounts, plus:)
      - ..:/app
      - venv:/venv
      - ${HOME}:/host-home:ro                  # real data, READ-ONLY, for `make dev-real`
  web:
    <<: *dev
    command: sh -c "pnpm --dir web install --frozen-lockfile && pnpm --dir web dev --host 0.0.0.0"
    environment: { TETHER_API_URL: "http://api:8765" }   # Vite proxies /api here
    ports: ["127.0.0.1:5173:5173"]
    depends_on: [api]
  docs:
    <<: *dev
    profiles: [docs]
    command: sh -c "pnpm --dir site install --frozen-lockfile && pnpm --dir site dev --host 0.0.0.0"
    ports: ["127.0.0.1:4321:4321"]
  tools:
    <<: *dev
    profiles: [tools]                          # never started by `up`; used by `docker compose run`

volumes: { venv: {}, web-modules: {}, site-modules: {} }
```

**Why named volumes for `/venv` and `node_modules`?** The repo is mounted from your disk, but installed packages are built for the container's Linux. Keeping them in Docker volumes means your checkout stays clean, and the host never sees files it can't use.

**Why does the container user get your UID?** The Makefile passes `TETHER_UID=$(id -u)` and `TETHER_GID=$(id -g)` when it builds the image. Files the containers create in the mounted repo (generated docs, `uv.lock` updates, snapshots in tests) then belong to you, not to `root`.

> [!NOTE]
> **macOS:** Docker Desktop passes file-change events into containers, so reload works. If a watcher ever misses changes, set `WATCHFILES_FORCE_POLLING=true` for `api` and `CHOKIDAR_USEPOLLING=true` for `web`: slower, but reliable.

### 6.3 First run

```bash
git clone https://github.com/tether-org-ai/tether-ai && cd tether-ai
make setup      # build the dev image, install deps in the volumes, point git at .githooks/
make dev        # start api + web; open http://localhost:5173
```

```mermaid
flowchart LR
  B["Your browser<br/>localhost:5173"] -->|published port| V["web container<br/>Vite :5173"]
  V -->|proxy /api| F["api container<br/>tether serve --reload :8765"]
  F --> H[("Fake home<br/>/app/tests/fixtures/home")]
  E["You save a file<br/>in your editor"] -.bind mount.-> V & F
```

> [!IMPORTANT]
> By default the app reads a **fake home folder** built from the fixture kit. `make dev-real` restarts `api` on your real sessions through `/host-home`, which is mounted **read-only**: a bug in your branch can never rewrite your real `~/.claude`.

### 6.4 Commits and hooks

Git runs on the host; the checks run in the container. The repo ships its hooks in `.githooks/`, and `make setup` runs `git config core.hooksPath .githooks`:

| Hook | Runs on the host | Which calls |
|---|---|---|
| `pre-commit` | `docker compose … run --rm tools pre-commit run` | ruff, eslint, gitleaks, end-of-file fixes |
| `commit-msg` | `docker compose … run --rm tools pre-commit run --hook-stage commit-msg --commit-msg-filename "$1"` | The Conventional Commit check |

So `git commit` works from your terminal or your editor, and a bad message or a leaked token is still caught before the commit exists. Claude works the same way: it edits files, runs `make check`, commits with git on the host, and pushes `dev` at the end of a phase.

### 6.5 The Makefile is the menu

You run `make` on the host; each target calls Docker Compose for you.

| Command | Does |
|---|---|
| `make setup` | Build the dev image, install deps into the volumes, enable `.githooks/` |
| `make dev` | Start `api` + `web` with live reload, on fixtures (`docker compose up -d`, in the background: `make logs` follows the output, `make stop` stops it) |
| `make dev-real` | Same, but `api` reads your real data through the read-only `/host-home` |
| `make stop` | Stop the stack |
| `make shell` | Open a shell in a `tools` container |
| `make test` | `pytest` + `vitest` in `tools` |
| `make e2e` | Build, start a server on fixtures, run Playwright in `tools` |
| `make lint` | ruff, mypy, import-linter, eslint, `tsc --noEmit` in `tools` |
| `make check` | `lint` + `test` + `docs-check`: what Claude runs before every commit |
| `make build` | Web app → wheel (`dist/*.whl`) |
| `make docker` | Build the production image (`docker/Dockerfile`) |
| `make docs` | Start the `docs` service at `localhost:4321/tether-ai/` |
| `make docs-check` | Check `docs/` rules (one title, allowed front matter, links, images) and that generated references are fresh |
| `make openapi` | Export the OpenAPI document to `web/openapi.json` and regenerate the web app's typed client from it (the docs site copies it into `docs/reference/` with the CLI reference) |
| `make clean` | Remove the stack and its volumes (a fresh install next time) |

> [!TIP]
> **🎓 Lesson: the environment is code too.** "Works on my machine" disappears when the machine is a file in the repo. A new contributor, Claude and you all run the same image with the same tool versions, and upgrading Node becomes a reviewed commit instead of a wiki page.

---

## 7. Packaging and the `uvx` install

### 7.1 What `uvx tether-hub` does

```mermaid
sequenceDiagram
  actor U as User
  participant X as uvx
  participant P as PyPI
  participant T as tether (process)
  U->>X: uvx tether-hub
  X->>P: resolve latest tether-hub wheel + deps
  X->>X: create a cached, isolated environment
  X->>T: run the `tether-hub` command
  T->>T: detect agents, open ~/.tether, start server on 127.0.0.1:8765
  T-->>U: opens /setup on first run (the code is printed on the console; create the admin), /login after that
```

The user needs no Node.js and no clone: the wheel already contains the built React app.

### 7.2 The pieces in `pyproject.toml`

```toml
[project]
name = "tether-hub"
version = "0.1.0"                    # updated by release-please, never by hand
requires-python = ">=3.11"
dependencies = ["fastapi", "uvicorn[standard]", "pydantic>=2", "typer", "rich",
                "watchfiles", "tomlkit", "orjson", "psutil", "structlog"]

[project.scripts]
tether = "tether.cli:app"            # the main command
tether-hub = "tether.cli:app"        # alias so `uvx tether-hub` works

[project.entry-points."tether.adapters"]   # plug-in discovery (NFR-MAINT-01)
claude         = "tether.adapters.claude:Adapter"          # Claude Code CLI and Claude Desktop
codex          = "tether.adapters.codex:Adapter"
cursor         = "tether.adapters.cursor:Adapter"
cursor-cli     = "tether.adapters.cursor_cli:Adapter"
opencode       = "tether.adapters.opencode:Adapter"
antigravity    = "tether.adapters.antigravity:Adapter"
antigravity-cli = "tether.adapters.antigravity_cli:Adapter"
copilot-cli    = "tether.adapters.copilot_cli:Adapter"
copilot        = "tether.adapters.copilot:Adapter"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/tether"]
artifacts = ["src/tether/web/dist/**"]   # include the git-ignored built SPA

[tool.hatch.build.hooks.custom]          # runs hatch_build.py
```

`hatch_build.py` checks that `src/tether/web/dist/index.html` exists and fails the build if it doesn't, so a wheel can never ship without its UI.

### 7.3 Build pipeline

```mermaid
flowchart LR
  A["web/ (TS)"] -->|pnpm build| B["web/dist"] -->|copy| C["src/tether/web/dist"]
  D["src/tether (Python)"] --> E{"uv build<br/>+ build hook"}
  C --> E
  E --> F["dist/tether_ai-0.2.0-py3-none-any.whl"]
  E --> G["dist/tether_ai-0.2.0.tar.gz"]
  F -->|smoke test| H["uvx --from dist/*.whl tether doctor"]
```

| Install method | Command | Good for |
|---|---|---|
| Try once | `uvx tether-hub` | First look, always the latest |
| Install | `uv tool install tether-hub` | Daily use; `tether` on your `PATH` |
| Alternative | `pipx install tether-hub` | People who already use pipx |
| Pin a version | `uvx tether-hub@0.2.1` | Reproducing a bug report |
| Upgrade | `uv tool upgrade tether-hub` | |

> [!TIP]
> **🎓 Lesson: entry points are a plug-in system for free.** `[project.entry-points."tether.adapters"]` lets *any* installed package register an adapter. A community member can publish `tether-adapter-zed` on PyPI, and Tether.ai discovers it with `importlib.metadata.entry_points(group="tether.adapters")`, with no change to our code.

---

## 8. Docker image and one-command setup

### 8.1 The image

```dockerfile
# docker/Dockerfile
# ---- stage 1: build the web app ----
FROM node:22-slim AS web
WORKDIR /src
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml web/
RUN pnpm --dir web install --frozen-lockfile          # cached unless deps change
COPY web/ web/
RUN pnpm --dir web build

# ---- stage 2: build the wheel ----
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
WORKDIR /src
COPY . .
COPY --from=web /src/web/dist src/tether/web/dist
RUN uv build --wheel

# ---- stage 3: small runtime image ----
FROM python:3.12-slim AS runtime
COPY --from=build /src/dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && rm /tmp/*.whl
ENV TETHER_HOME=/data TETHER_CONTAINER=1
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health')"
ENTRYPOINT ["tether", "serve", "--host", "0.0.0.0", "--no-browser"]
```

| Stage | Contains | In the final image? |
|---|---|---|
| `web` | Node, pnpm, all JS deps | No |
| `build` | uv, sources, build tools | No |
| `runtime` | Python + the installed wheel | **Yes**, about 150 MB instead of 1 GB+ |

> [!TIP]
> **🎓 Lesson: multi-stage builds and layer caching.** Copy the lock file and install dependencies *before* copying the source. Docker caches each layer, so a code change doesn't re-download every package. Order your Dockerfile from "rarely changes" to "changes every commit".

### 8.2 The Compose file

```yaml
# docker/compose.yaml
name: tether
services:
  tether:
    image: ghcr.io/tether-org-ai/tether-ai:latest
    user: "${TETHER_UID:-1000}:${TETHER_GID:-1000}"   # write files as YOU, not root
    ports: ["127.0.0.1:8765:8765"]                    # only reachable from this machine
    environment:
      TETHER_HOME_MAP: "${HOME}=/host-home"           # translate paths both ways
      # first start: the setup URL (one-time code) is printed in `docker compose logs tether`
    volumes:
      - ${HOME}/.tether:/data                         # mkdir -p ~/.tether first, or Docker makes it root's
      - ${HOME}/.claude:/host-home/.claude:ro         # read-only: v0.1 only reads
      - ${HOME}/.claude.json:/host-home/.claude.json:ro
      - ${HOME}/.config/Claude:/host-home/.config/Claude:ro
    restart: unless-stopped
```

### 8.3 One command to run it

```bash
mkdir -p ~/.tether \
  && curl -fsSL https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docker/compose.yaml -o compose.yaml \
  && TETHER_UID=$(id -u) TETHER_GID=$(id -g) docker compose up -d \
  && docker compose logs tether | grep -A4 "no admin account"
```

> [!WARNING]
> We use `TETHER_UID` and not `UID` on purpose: in Bash, `UID` is a **read-only** shell variable, so `UID=$(id -u) docker compose up` fails with `UID: readonly variable`. Small details like this are why you test the README commands in CI.

### 8.4 Publishing the image to GHCR

| Tag | Points to | Who uses it |
|---|---|---|
| `0.2.1` | That exact release | Production, reproducible setups |
| `0.2` | Latest patch of 0.2 | People who want fixes but no new features |
| `latest` | Latest stable release | The one-command setup |
| `edge` | Latest commit on `main` | Testers |
| `sha-3f9a1c2` | One commit | Debugging |

- Built for `linux/amd64` and `linux/arm64` (Raspberry Pi, Apple Silicon servers) with `docker buildx`.
- Tags generated by `docker/metadata-action` from the git tag.
- A provenance attestation (`actions/attest-build-provenance`) proves the image was built by our workflow from our commit.
- GHCR packages start **private**: after the first push, set the package to public in its settings and link it to the repository.

> [!TIP]
> **🎓 Lesson: never run containers as root if they write to the host.** Files created by root inside a bind mount become root-owned on your disk, and the user can't edit their own `~/.claude` afterwards. `user: "UID:GID"` is the fix.

---

## 9. CI/CD with GitHub Actions

### 9.1 Workflows

| File | Trigger | Jobs | Must pass to merge? |
|---|---|---|---|
| `ci.yml` | Pull request, push to `dev` or `main` | lint · type check · Python tests (Linux × 3.11–3.13, required; macOS × 3.12, informational) · web tests · Playwright · build wheel + smoke test · Docker build (no push) · `make docs-check` | ✅ Yes |
| `commits.yml` | Pull request | **Every commit** in the PR is a Conventional Commit (commitlint). The PR title is free text | ✅ Yes |
| `release.yml` | Push to `main` | release-please; on release: dispatch `publish.yml` for the new tag | — |
| `publish.yml` | Dispatched by `release.yml`; manual dry run | tag check → wheel → PyPI (approval) → GHCR image + attestation, **website to GitHub Pages** | — |
| `docs.yml` | Pull request touching `docs/**` or `site/**`; manual | PR: build the site and check links, no deploy. Manual run: rebuild and deploy a release tag that is on `main` (default: the latest) | ✅ Yes, on PRs that touch docs |
| `nightly.yml` | Daily 02:00 UTC | benchmarks · Playwright on macOS · real-agent job · `pip-audit` · `pnpm audit` · `edge` image | — |
| `codeql.yml` | PR + weekly | CodeQL for Python, JS/TS and Actions | ✅ Yes |
| `scorecard.yml` | Weekly | OpenSSF Scorecard (supply-chain health score) | — |

### 9.2 From pull request to release

```mermaid
flowchart TD
  T["Tasks committed on dev<br/>one Conventional Commit each"] --> A["End of phase: push dev,<br/>open PR dev → main<br/>'Tier 1 · Phase 2: Foundations'"]
  A --> B{"ci.yml + commits.yml<br/>+ docs.yml + codeql"}
  B -- red --> X["Fix commit on dev, push"] --> B
  B -- green --> C["You review the phase"]
  C --> D["Create a merge commit<br/>every task commit kept"]
  D --> E["release.yml runs release-please"]
  E --> F["Release PR opened/updated<br/>'chore(main): release 0.2.0'<br/>bumps version + CHANGELOG"]
  F -->|maintainer merges when ready| G["Tag v0.2.0 + GitHub Release<br/>release.yml dispatches publish.yml"]
  G --> H["check tag · build wheel → PyPI<br/>(trusted publishing, approval)"]
  H --> I["buildx → GHCR<br/>0.2.0 · 0.2 · latest + attestation"]
  H --> K["build site/ from the tag<br/>→ GitHub Pages"]
```

### 9.3 A CI workflow, annotated

```yaml
# .github/workflows/ci.yml (shortened)
name: ci
on:
  pull_request:
  push: { branches: [dev, main] }

permissions: { contents: read }          # least privilege by default

concurrency:                             # cancel old runs of the same PR
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  python:
    strategy:
      matrix:
        os: [ubuntu-latest]              # required; macOS is a separate, informational job (see below)
        python: ["3.11", "3.12", "3.13"]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4                    # pin to a commit SHA in the real file
      - uses: astral-sh/setup-uv@v6
        with: { enable-cache: true, python-version: "${{ matrix.python }}" }
      - run: uv sync --locked                        # fail if uv.lock is out of date
      - run: uv run ruff check && uv run ruff format --check
      - run: uv run mypy src && uv run lint-imports
      - run: uv run pytest --cov=tether --cov-fail-under=80

  python-macos:                                      # runs on every PR, but is not a required check: the Free plan
    runs-on: macos-latest                            # has few macOS machines, and waiting for one must not hold a merge
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
        with: { enable-cache: true, python-version: "3.12" }
      - run: uv sync --locked && uv run pytest

  web:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
      - uses: actions/setup-node@v4
        with: { node-version: lts/*, cache: pnpm, cache-dependency-path: web/pnpm-lock.yaml }
      - run: pnpm --dir web install --frozen-lockfile
      - run: pnpm --dir web lint && pnpm --dir web typecheck && pnpm --dir web test

  package:
    needs: [python, web]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: make build                              # web → wheel
      - run: uvx --from dist/*.whl tether doctor     # the wheel actually runs
      - run: docker build -f docker/Dockerfile .     # the image still builds
```

> [!TIP]
> **🎓 Lessons hidden in that file:**
> - `permissions: contents: read`: a workflow gets only the access it needs. A compromised step can't push code.
> - `concurrency`: pushing 3 commits quickly doesn't run CI 3 times.
> - `--locked` / `--frozen-lockfile`: CI uses exactly the versions in the lock file, so "works on my machine" means "works in CI".
> - Caching (`enable-cache`, `cache: pnpm`) cuts minutes from every run.
> - **Pin actions to a commit SHA** (`actions/checkout@<40-char-sha> # v4`). A tag like `v4` can be moved by whoever controls that repo; a SHA can't. Dependabot keeps the SHAs up to date.

### 9.4 Secrets and environments

| Need | How | Why not a token |
|---|---|---|
| Publish to PyPI | **Trusted publishing**: PyPI trusts our `publish.yml` through OIDC (`id-token: write`) | No long-lived PyPI token to leak |
| Push to GHCR | The built-in `GITHUB_TOKEN` with `packages: write` | Expires when the job ends |
| Deploy Pages | `pages: write` + `id-token: write` on the `site` job only | Same |
| Manual approval for releases | GitHub **environment** `pypi` with a required reviewer | A human confirms each publish |

---

## 10. Versions, tags and releases

### 10.1 Semantic versioning

`MAJOR.MINOR.PATCH`, for example `0.2.1`:

| Part | Bump when | Example commit |
|---|---|---|
| PATCH | Bug fix, nothing new | `fix(codex): read rollout files with BOM` |
| MINOR | New feature, backwards compatible | `feat(sharing): import .tether packages` |
| MAJOR | Breaking change | `feat!: rename data folder` or a `BREAKING CHANGE:` footer |

Before 1.0, the project is allowed to change fast. Releases map to the SRS plan:

```mermaid
timeline
  title Release plan (SRS section 12)
  R1 · v0.1 : Read-only hub : Claude Code, Claude Desktop, Codex, Cursor, OpenCode, Antigravity : search, view, export : admin login : Docker image
  R2 · v0.2 : Safe writes : snapshots and undo : delete, prune, fork, transfer : sharing (.tether)
  R3 · v0.3 : More writes : Cursor, OpenCode, Antigravity : Gemini CLI : handoff, sync groups
  R4 · v1.0 : Stable : Windows : full docs
```

### 10.2 Conventional Commits → automatic releases

Every **commit** on `dev` follows `type(scope): summary`, because every commit reaches `main` unchanged (we merge with merge commits, never squash):

| Type | Appears in changelog as | Bumps |
|---|---|---|
| `feat` | Features | minor (patch before 1.0 if configured) |
| `fix` | Bug Fixes | patch |
| `perf` | Performance | patch |
| `docs`, `test`, `ci`, `build`, `refactor`, `chore` | hidden or grouped | none |
| `!` or `BREAKING CHANGE:` | ⚠ Breaking changes | major (minor before 1.0) |

**release-please** reads those commits and keeps one "Release PR" open. Merging it is the release button.

The "Merge pull request #N from tether-org-ai/dev" commits are **not** Conventional Commits, so release-please skips them and counts only the task commits inside. That's why phase PR titles are plain text ("Tier 1 · Phase 2: Foundations"): a Conventional title on the merge commit would be counted a second time.

```mermaid
gitGraph
  commit id: "chore: initial commit"
  branch dev
  checkout dev
  commit id: "build: add pyproject"
  commit id: "ci: add ci workflow"
  checkout main
  merge dev id: "Merge PR: Phase 0.1"
  checkout dev
  commit id: "feat(index): FTS search"
  commit id: "fix(codex): BOM"
  checkout main
  merge dev id: "Merge PR: Phase 4.1"
  branch release-please--branches--main
  checkout release-please--branches--main
  commit id: "chore(main): release 0.1.0"
  checkout main
  merge release-please--branches--main id: "Merge release PR" tag: "v0.1.0"
  checkout dev
  merge main id: "sync dev with main"
  commit id: "feat(engine): snapshots"
```

```jsonc
// .github/release-please-config.json
{
  "packages": {
    ".": {
      "release-type": "python",             // bumps version in pyproject.toml
      "package-name": "tether-hub",
      "bump-minor-pre-major": true,          // breaking changes bump 0.x → 0.(x+1), not 1.0
      "include-component-in-tag": false,     // tags look like v0.2.0
      "changelog-sections": [
        { "type": "feat", "section": "Features" },
        { "type": "fix",  "section": "Bug Fixes" },
        { "type": "perf", "section": "Performance" },
        { "type": "docs", "section": "Documentation", "hidden": true }
      ],
      "extra-files": [                       // keep the tether-hub entry in uv.lock in step (CI runs uv sync --locked)
        { "type": "toml", "path": "uv.lock", "jsonpath": "$.package[?(@.name.value=='tether-hub')].version" }
      ]
    }
  }
}
```

```yaml
# .github/workflows/release.yml (core)
on: { push: { branches: [main] } }
permissions: { contents: read }
jobs:
  release-please:
    runs-on: ubuntu-latest
    permissions: { contents: write, issues: write, pull-requests: write }
    outputs:
      created: ${{ steps.rp.outputs.release_created }}
      tag: ${{ steps.rp.outputs.tag_name }}
    steps:
      - id: rp
        uses: googleapis/release-please-action@<sha> # v5
        with:
          config-file: .github/release-please-config.json
          manifest-file: .github/.release-please-manifest.json

  publish:
    needs: release-please
    if: needs.release-please.outputs.created == 'true'
    permissions: { actions: write }       # may start a workflow, nothing else
    runs-on: ubuntu-latest
    steps:
      - env: { GH_TOKEN: "${{ github.token }}", TAG: "${{ needs.release-please.outputs.tag }}" }
        run: gh workflow run publish.yml --repo "$GITHUB_REPOSITORY" --ref main -f tag="$TAG"
```

```yaml
# .github/workflows/publish.yml (core)
on:
  workflow_dispatch:
    inputs:
      tag: { required: true, type: string }
      dry_run: { type: boolean, default: false }   # build and test everything, publish nothing
permissions: {}
concurrency: { group: publish, cancel-in-progress: false }
jobs:
  guard:      # checkout main; run main's scripts/check_release_tag.py on the tag's files:
              # vX.Y.Z, pyproject.toml and uv.lock agree, the commit is on main. Outputs version, minor, sha.
  build:      # needs guard; checkout that sha; web app + uv build; smoke-test the wheel; upload "dist"
  pypi:
    needs: [guard, build]
    if: ${{ !inputs.dry_run }}
    environment: pypi                     # requires the maintainer's approval
    permissions: { id-token: write }      # trusted publishing, nothing else
    steps:
      - uses: actions/download-artifact@<sha> # v8
        with: { name: dist, path: dist }
      - uses: pypa/gh-action-pypi-publish@<sha> # v1
        with: { skip-existing: true }     # a re-run after a partial failure does not fail
  image:      # needs pypi (or a dry run): smoke-test amd64, then push amd64 + arm64 as X.Y.Z, X.Y, latest
              # to ghcr.io/tether-org-ai/tether-ai with actions/attest-build-provenance
  site:       # same condition: checkout the sha, ./.github/actions/build-site
  pages:      # needs site, not on a dry run: environment github-pages, actions/deploy-pages
```

> [!IMPORTANT]
> **Why `release.yml` dispatches a separate `publish.yml`.** Two GitHub and PyPI rules decide it. release-please creates the release with the built-in `GITHUB_TOKEN`, and GitHub starts no workflow from events made with that token, except `workflow_dispatch` and `repository_dispatch`: a workflow waiting for `release: published` would never run. And PyPI refuses a reusable workflow (`workflow_call`) as a trusted publisher. So the publish steps live in a top-level workflow that `release.yml` starts with `gh workflow run`, on `main` because the `pypi` and `github-pages` environments deploy only from `main`. It builds the tag's commit, which its first job checks is on `main`. One release is still one publish run, and the image and the site wait for PyPI, so nothing else goes out for a version PyPI did not take.

> [!TIP]
> **🎓 Lesson: releases are boring on purpose.** A release is "merge a PR". The version number, changelog, tag, GitHub release, PyPI upload, Docker push and website all follow from it. When releasing is boring, you release often, and small releases are easy to debug.

### 10.3 Pre-releases and hotfixes

- **Release candidates**: before a big release (R2 changes how we write files!), publish `0.2.0rc1` to PyPI (`uvx tether-hub@0.2.0rc1`) and image tag `0.2.0-rc.1`, and ask early users to test.
- **Hotfix**: a `fix:` PR merged to `main` produces a patch release. Before 1.0 we don't maintain old branches; after 1.0, a `release/1.x` branch can receive backported fixes.

---

## 11. Documentation website (Astro + Starlight)

### 11.1 The principle

Docs are written **once**, in `docs/`, as plain Markdown that reads well on GitHub. The website in `site/` is a *build output* of that folder, and it ships **with each release**, like the wheel and the Docker image.

```mermaid
flowchart LR
  subgraph Repo["tether-ai at tag vX.Y.Z"]
    D["docs/**/*.md<br/>(source of truth)"]
    G["docs/reference/<br/>cli.md · uir-1.0.json · openapi.json<br/>(generated, committed)"]
    B["docs/design/brand/<br/>logo · tokens.json"]
    L["site/src/pages/index.astro<br/>(landing page)"]
  end
  D & G & B --> SY["site/scripts/sync-docs.mjs<br/>• copy into src/content/docs<br/>• add front matter (title from # H1)<br/>• rewrite links: ./SDD.md → ../sdd/<br/>• links outside docs/ → GitHub URLs"]
  SY --> AS["Astro + Starlight build<br/>+ astro-mermaid"]
  L --> AS
  AS --> LV["starlight-links-validator<br/>(fail on broken links)"]
  LV --> PF["Pagefind search index"]
  PF --> GP["GitHub Pages<br/>tether-org-ai.github.io/tether-ai/"]
```

**When the site changes:**

| Event | What happens to the site |
|---|---|
| A pull request touches `docs/` or `site/` | `docs.yml` builds it and checks links. Nothing is published |
| A phase PR is merged into `main` | Nothing yet. The change waits for the next release |
| A release is cut (release PR merged) | `publish.yml` (started by `release.yml`) builds the site from the new tag and publishes it, after PyPI and next to GHCR |
| Urgent doc fix between releases | Cut a patch release. `docs.yml` publishes release tags only, so the site never shows docs for code nobody can install |
| Re-publish the current release (e.g. after a theme fix) | Run `docs.yml` by hand with an empty ref: it rebuilds from the latest release tag |

So the website always matches what `uvx tether-hub` installs today. A user never reads about a feature that isn't released yet.

**Why a sync step?** Starlight loads pages only from `site/src/content/docs/` (its `docsLoader()` has a fixed folder), and every page needs a `title` in its front matter. The sync script bridges our plain Markdown to that: it copies files, turns the first `# Heading` into `title:`, and rewrites `.md` links into site URLs. The generated folder is git-ignored.

**Why commit the generated references?** The CLI reference and the UIR schema come from Python code. If `make openapi` generates them into `docs/reference/` and CI fails when they are stale, the site build only needs Node, not Python. The HTTP API is private to the dashboard, so its OpenAPI file is a contributor reference, listed under Contributing rather than in the user docs.

### 11.2 Site structure (Diátaxis)

Good docs separate four kinds of writing. We use folders for them:

| Folder in `docs/` | Kind | Answers | Example page |
|---|---|---|---|
| `getting-started/` | Tutorial | "Teach me" | Install with `uvx`, find your first session |
| `guides/` | How-to | "Help me do X" | Send a session to Codex; share a `.tether` file; run with Docker |
| `concepts/` | Explanation | "Help me understand" | Why every write is undoable; what the UIR is |
| `reference/` | Reference | "Give me the facts" | CLI commands, config keys, UIR schema |
| `contributing/` | For contributors | "How do I help?" | Dev setup, writing an adapter, the internal API, release guide |
| `project/` (SRS, SDD, ADRs, this handbook, the map) | Design records | "Why is it like this?" | ADR-13: Starlight for docs |

The landing page (`/`) is not a doc: it is an Astro page in `site/src/pages/`.

### 11.3 Configuration sketch

```js
// site/astro.config.mjs
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import mermaid from 'astro-mermaid';                  // renders ```mermaid blocks
import starlightLinksValidator from 'starlight-links-validator';

export default defineConfig({
  site: 'https://tether-org-ai.github.io',
  base: '/tether-ai',                                 // project pages live under /<repo-name>
  integrations: [
    mermaid(),
    starlight({
      title: 'Tether.ai',
      logo: { light: './src/assets/tether-mark.svg', dark: './src/assets/tether-mark-on-dark.svg' },
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/tether-org-ai/tether-ai' }],
      editLink: { baseUrl: 'https://github.com/tether-org-ai/tether-ai/edit/main/docs/' }, // edit the SOURCE file
      plugins: [starlightLinksValidator()],
      sidebar: [
        { label: 'Getting started', autogenerate: { directory: 'getting-started' } },
        { label: 'Guides',          autogenerate: { directory: 'guides' } },
        { label: 'Concepts',        autogenerate: { directory: 'concepts' } },
        { label: 'Reference',       autogenerate: { directory: 'reference' } },
        { label: 'Contributing',    autogenerate: { directory: 'contributing' } },
        { label: 'Project',         autogenerate: { directory: 'project' } },
      ],
    }),
  ],
});
```

The release deploy is the `site` and `pages` jobs in `publish.yml` (section 10.2). `docs.yml` covers the other two cases, PR checks and manual runs:

```yaml
# .github/workflows/docs.yml (core)
on:
  pull_request: { paths: ["docs/**", "site/**"] }
  workflow_dispatch:
    inputs:
      ref: { description: "Release tag to publish, such as v0.1.0 (empty = latest release)", required: false }
permissions: { contents: read }
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { ref: "${{ inputs.ref || github.ref }}", fetch-depth: 0 }
      - if: github.event_name == 'workflow_dispatch' && inputs.ref == ''
        run: git checkout "$(git describe --tags --abbrev=0)"   # latest release tag
      - uses: withastro/action@v3          # sync, build, check links, upload artifact
        with: { path: site }
  deploy:
    if: github.event_name == 'workflow_dispatch'      # PRs only build; they never publish
    needs: build
    permissions: { pages: write, id-token: write }
    environment: { name: github-pages, url: "${{ steps.d.outputs.page_url }}" }
    runs-on: ubuntu-latest
    steps:
      - id: d
        uses: actions/deploy-pages@v4
```

A manual run accepts only a published release tag (`vX.Y.Z`, checked with `gh release view`) whose commit is on `main`, never a branch, so the site can't show docs for code nobody can install. `tests/test_workflows.py` runs that step with a fake `gh`.

**One-time setup:** make the repo public (GitHub Free doesn't publish Pages from private repos), then **Settings → Pages → Source: GitHub Actions**.

> [!NOTE]
> **Diagrams and HTML in docs.** GitHub renders ` ```mermaid ` blocks natively, and the site renders them with `astro-mermaid`, so Mermaid is our diagram format. GitHub strips `<style>` tags and `style=""` attributes from Markdown, so we stick to tables, `<details>`, `<img>`, `<kbd>`, `<sub>` and alert blocks (`> [!NOTE]`), which work in both places. Starlight shows alert blocks as plain quotes unless we add a small remark plugin to turn them into its asides; the sync script can do that conversion.

> [!TIP]
> **🎓 Lesson: docs are code, and they ship with the code.** They live in the same repo, go through the same PRs, have CI checks (broken links fail the build), and are released with the version they describe. Docs written in a separate wiki go stale; docs that fail CI when they break, and that publish with each release, stay correct.

**Later (at 1.0):** versioned docs with the `starlight-versions` plugin, so users of 1.x and 2.x each see their version.

---

## 12. Project management: branches, the map, tags and releases

GitHub Issues are open for **bug reports and ideas from users**. We don't use them, project boards or labels to plan our own work: the plan lives in the **implementation map** (`docs/project/implementation-map.md`), progress shows in the **commit history**, and what shipped shows in **tags and releases**.

### 12.1 How work flows

The map splits the work into **tiers → phases → tasks**. Each task becomes exactly **one commit**; each phase becomes **one pull request**; a tier ends with a **release**.

```mermaid
flowchart LR
  M["Map task<br/>ID · goal · files · done check"] --> C["One commit on dev<br/>Conventional message<br/>+ ticks the task's checkbox"]
  C -->|next task| M
  C -->|phase complete| P["Claude pushes dev<br/>and opens PR dev → main"]
  P --> R["CI green → you review<br/>and merge (merge commit)"]
  R -->|tier complete| RL["You merge the release PR<br/>→ tag vX.Y.Z + release"]
  RL --> S["dev synced with main"]
  R -->|more phases| M
  S --> M
```

| Who | Does |
|---|---|
| 🤖 Claude | Implements tasks, one commit each; runs checks before every commit; pushes `dev` and opens the phase PR; fixes CI failures with new commits |
| 🧑 You | Manual tasks marked 🧑 in the map (accounts, settings, real-agent checks); reviews and merges every PR; merges the release PR and approves the PyPI publish |

### 12.2 Branches

| Branch | Who writes to it | Rules |
|---|---|---|
| `main` | Only merged pull requests (phase PRs from `dev`, and release-please's release PR) | Default branch. Protected: PR required, status checks required, no force-push, no deletion |
| `dev` | All development, by Claude, directly. **No feature branches** | No force-push, no deletion. Rewriting pushed history would break the next PR |
| `release-please--branches--main` | The release-please bot | Never edited by hand |

**While a phase PR is open, Claude doesn't push new commits to `dev`.** A PR shows the live state of its branch, so anything pushed to `dev` would silently join the PR under review. Claude can keep committing locally and pushes once you've merged.

### 12.3 Merging: merge commits only

| Merge button | What it does to our task commits | Use it? |
|---|---|---|
| Create a merge commit | Keeps every commit with its original ID, adds one merge commit | ✅ The only one enabled |
| Squash and merge | Collapses the whole phase into one commit | ❌ Loses the one-commit-per-task history |
| Rebase and merge | Copies the commits onto `main` with **new IDs** | ❌ `dev` keeps the old IDs, so the next PR shows them again and conflicts |

In **Settings → General → Pull Requests**: allow merge commits only, untick squash and rebase. Leave "Require linear history" **off** in the ruleset, because merge commits aren't linear.

> [!NOTE]
> **No required approvals.** Claude opens PRs through your GitHub account, and GitHub doesn't let anyone approve their own PR, so a "1 approval" rule would block every merge. Your review is the merge itself. Required status checks still guard `main`.

### 12.4 Keeping `dev` and `main` in step

- **After a phase PR is merged:** `main` has one extra merge commit. Nothing to do; the next PR from `dev` works as is.
- **After a release:** `main` has the release commit (new version and changelog). Before starting the next phase, Claude merges `main` into `dev` (`git merge origin/main`). Otherwise `dev` would still have the old version number.
- **Release PR checks:** release-please opens its PR with the built-in `GITHUB_TOKEN`, so GitHub holds its CI runs until someone with write access clicks **Approve workflows to run** on the PR. That's you, once per release.
- **Dependabot:** set `target-branch: dev` and `commit-message: { prefix: "build", include: "scope" }` in `dependabot.yml`, so update PRs go to `dev` with Conventional messages.

### 12.5 Tracking the work

| Question | Where the answer lives |
|---|---|
| What's left to do? | Unticked checkboxes in the map |
| Who does a task? | The owner mark in the map: 🧑 you, 🤖 Claude |
| What did a task change? | Its single commit (`git log --oneline dev`) |
| Where are we? | The open phase PR, and the latest tag |
| What shipped in a version? | The GitHub release notes and `CHANGELOG.md`, both written by release-please |
| A bug was found | Claude adds a task to the current phase (or a fix phase) in the map; the fix is a `fix:` commit like any other |

Issues stay on for users: a confirmed bug becomes a task in the map, and its fix commit closes the issue (`Fixes #N` in the commit body). Security reports never go to Issues; they use private vulnerability reporting.

### 12.6 Repository files that shape behaviour

| File | Purpose |
|---|---|
| `docs/project/implementation-map.md` | The plan: tiers, phases, tasks, owners, done checks, commit messages |
| `.github/PULL_REQUEST_TEMPLATE.md` | Phase PR body: the phase's tasks (ticked), what to check by hand, requirement IDs, screenshots |
| `.github/dependabot.yml` | Weekly dependency updates, aimed at `dev` |
| `.pre-commit-config.yaml` | Includes a `commit-msg` hook that rejects non-Conventional messages before they're even committed |
| Rulesets on `main` and `dev` | Section 12.2 |
| `CONTRIBUTING.md` | Setup, the `dev` branch, commit style, one task per commit |
| `SECURITY.md` | How to report a vulnerability privately |
| `CODE_OF_CONDUCT.md` | Contributor Covenant |
| `docs/adr/NNNN-title.md` | Architecture Decision Records: context, decision, consequences |

> [!TIP]
> **🎓 Lesson: write decisions down.** In six months nobody remembers *why* the engine only writes through plans. An ADR is half a page that saves an hour-long debate. The SDD already lists ADR-1 to ADR-13; each becomes a file in `docs/adr/`.

### 12.7 Definition of Done

**A task** is done when:

- [ ] Its done check from the map passes.
- [ ] Lint, type checks and the affected tests pass locally.
- [ ] Docs in `docs/` are updated if behaviour changed.
- [ ] It is exactly one commit, with the map's Conventional message, and it ticks its own checkbox in the map.

**A phase** is done when:

- [ ] Every task in it is ticked.
- [ ] CI is green on the phase PR.
- [ ] You reviewed it and merged it with a merge commit.

> [!TIP]
> **🎓 Lesson: small commits are a debugging tool.** When every commit is one task and leaves the build green, `git bisect` can find the exact task that broke something in a few steps, and `git revert <sha>` can undo one task without touching the rest.

---

## 13. Quality, security and supply chain

### 13.1 The test pyramid for Tether.ai

```mermaid
flowchart TB
  E2E["🔺 End-to-end (Playwright + axe)<br/>AC-1…AC-14 flows, accessibility<br/><i>few, slow, high confidence</i>"]
  CON["Contract tests per adapter<br/>real anonymised fixtures, round trips"]
  FAULT["Fault injection on the engine<br/>crash after every step → fully applied or fully restored"]
  PROP["Property tests (Hypothesis)<br/>UIR round trips, TOML/JSON writers keep everything else"]
  UNIT["🟩 Unit tests (pytest, Vitest)<br/><i>many, fast</i>"]
  E2E --- CON --- FAULT --- PROP --- UNIT
```

### 13.2 Security layers

| Layer | Tool / practice | Catches |
|---|---|---|
| Before commit | `gitleaks` in pre-commit | API keys committed by accident |
| Code | CodeQL, ruff's security rules (`S`) | Injection, unsafe calls |
| Workflows | `zizmor`, `actionlint` | Risky GitHub Actions patterns, typos in workflow files |
| Dependencies | Dependabot, `pip-audit`, `pnpm audit` | Known vulnerable packages |
| Builds | Pinned action SHAs, lock files, `--locked` | Tampered or drifting dependencies |
| Releases | Trusted publishing, provenance attestations, SBOM | Proving where an artifact came from |
| Health score | OpenSSF Scorecard badge | Missing protections (branch rules, pinned deps, etc.) |
| Runtime | 127.0.0.1 by default, single-admin login with rate limits, Host/Origin checks, CSP | Websites attacking the local server (SDD section 15) |

> [!TIP]
> **🎓 Lesson: defence in depth.** No single check catches everything. Each layer is cheap; together they make an accident unlikely and an attack expensive.

---

## 14. Automation toolbox

| Tool | Where | What it automates | Setup effort |
|---|---|---|---|
| **pre-commit** | Your laptop | ruff, gitleaks, end-of-file, YAML checks before each commit | 🟢 Low |
| **ruff** | pre-commit + CI | Python lint and format in one fast tool | 🟢 Low |
| **mypy** (`--strict`) | CI | Type errors | 🟡 Medium |
| **import-linter** | CI | The layer rules (section 4.1) | 🟢 Low |
| **ESLint + Prettier** | pre-commit + CI | TS lint and format | 🟢 Low |
| **release-please** | Actions | Versions, changelog, tags, releases | 🟡 Medium |
| **Dependabot** | GitHub | Weekly update PRs for `uv`, `npm`, `github-actions`, `docker` | 🟢 Low |
| **commitlint** (`wagoid/commitlint-github-action`) | Actions | Every commit in a PR is a Conventional Commit | 🟢 Low |
| **conventional-pre-commit** | pre-commit `commit-msg` hook | Rejects a bad commit message before the commit exists | 🟢 Low |
| **CodeQL**, **zizmor**, **Scorecard** | Actions | Security analysis (section 13) | 🟢 Low |
| **lychee** | Actions (nightly) | Broken external links in README and docs | 🟢 Low |
| **Codecov** (optional) | Actions | Coverage comments on PRs | 🟢 Low |
| **Claude Code GitHub Action** (optional) | Actions | AI review comments when someone writes `@claude` on a PR | 🟡 Medium |

> [!TIP]
> **🎓 Lesson: automate the second time.** The first time you do a chore, do it by hand and write down the steps. The second time, automate it. Don't automate things you've never done: you'll automate the wrong thing.

---

## 15. AI-assisted development: MCP servers and skills

Tether.ai manages MCP servers and skills for *users*. We should use them well ourselves; it's also how we find the product's rough edges ("eat your own dog food").

### 15.1 Shared MCP servers (`.mcp.json` at the repo root)

| MCP server | What it gives your AI agent | Use it for |
|---|---|---|
| **Context7** | Current docs for libraries (FastAPI, Starlight, TanStack, release-please…) | Writing code against APIs that changed after the model's training |
| **Serena** | Semantic code navigation: find symbols, references, safe renames | Large refactors across `src/tether/` once code exists |
| **Playwright** | Drive a real browser | Debugging UI flows, reproducing e2e failures |
| **GitHub** | PRs, releases, Actions logs | "Summarise the failing CI on the phase PR" |
| **SQLite** (any SQLite MCP) | Query `index.db` / `history.db` | Debugging search ranking or the journal |

> Keep secrets out of `.mcp.json` (it's committed). Use environment variables like `${GITHUB_TOKEN}` instead of literal values.

### 15.2 Instructions for agents

| File | Read by | Contains |
|---|---|---|
| `CLAUDE.md` | Claude Code | Commands (`make test`…), layer rules, "never touch real agent folders in tests", where docs live |
| `AGENTS.md` | Codex, Cursor, Copilot, Gemini CLI and others | Same content: one file can import or link the other so they don't drift |

### 15.3 Project skills (`.claude/skills/<name>/SKILL.md`)

Skills are reusable, step-by-step playbooks for jobs this project repeats:

| Skill | When it's used | What it encodes |
|---|---|---|
| `new-adapter` | Adding an agent | Scaffold with `tether dev new-adapter`, the capability list, contract tests, docs page, `tested_versions` |
| `format-spike` | Verifying an agent's files (M2) | What to inspect, how to scrub fixtures, the `docs/formats/<agent>.md` template |
| `write-adr` | A design decision | ADR template, numbering, linking from the SDD |
| `srs-change` | Changing a requirement | Which IDs change, version bump and change log of the SRS, matching tasks in the map |
| `release` | Cutting a release | Pre-release checklist (section 17), RC testing, verifying PyPI/GHCR/Pages after |
| `fixture-scrub` | Adding test data | Running `tether dev scrub`, checking nothing private remains |

### 15.4 Hooks (`.claude/settings.json`)

- After the agent edits a Python file → run `ruff format` on it.
- Before the agent runs a shell command that touches `~/.claude`, `~/.codex`… outside `tests/fixtures` → block it.

> [!TIP]
> **🎓 Lesson: treat your AI tools like teammates.** Give them the same onboarding a human gets (CLAUDE.md / AGENTS.md), the same guard rails (hooks, CI), and the same review. And once Tether.ai's skills and MCP sync works, use it to keep these servers and skills identical across Claude Code, Codex and Gemini.

---

## 16. Your learning roadmap

Build in this order. Each milestone ends with something that runs, and teaches a new layer.

| Milestone | Build | 🎓 You'll learn | Done when |
|---|---|---|---|
| **M0 Bootstrap** | Repo skeleton, `pyproject.toml`, Vite app, Makefile, pre-commit, `ci.yml`, `release.yml`, Starlight site skeleton in `site/`, `docs.yml` | Packaging, CI basics, repo hygiene | CI green on a "hello" page served from the wheel; the site deploys from a manual `docs.yml` run |
| **M1 Foundations** | Domain + UIR models, settings, data folder, logging with redaction | Pydantic, JSON Schema, config precedence | `schemas/uir-1.0.json` generated in CI |
| **M2 Format spike** | Inspect real Claude Code, Desktop, Codex (CLI and app), Cursor, OpenCode and Antigravity files; `dev scrub`; fixtures | Reverse engineering, test data hygiene | `docs/formats/*.md` + fixtures |
| **M3 Read adapters** | Registry, entry points, six read adapters | Plug-ins, streaming parsers, contract tests | Contract read tests pass |
| **M4 Index + search** | SQLite schema, scanner, watcher, FTS5 | SQL, indexing, concurrency | Benchmarks meet targets |
| **M5 API + CLI** | FastAPI routers, auth, SSE, Typer commands | HTTP security, async, CLI design | API security tests pass |
| **M6 Web app** | Screens from `docs/design/ui-design.html` | React, data fetching, virtualised lists, a11y | Playwright AC-1…AC-5 green |
| **M7 Release v0.1** | release-please, PyPI, README GIFs | Shipping | `uvx tether-hub` works on a clean machine |
| **R2…** | Engine, plans UI, transfer, sharing | Transactions, fault injection, containers | AC-6…AC-14 |

**Your first week, concretely:**

1. Set up the repo once (checklist in section 17): `dev` branch, rulesets, merge commits only.
2. Read the implementation map's first tier: it lists every M0 task with its owner and commit message.
3. Do your 🧑 tasks, then review and merge each phase PR as it comes. Read the commits one by one: each is one small step, which is the best way to learn the codebase.
4. Write `docs/getting-started/index.md` *before* the code works. Writing the tutorial first shows you what the product must feel like.

---

## 17. Checklists

<details>
<summary><b>✅ New repository setup (once)</b></summary>

> The step-by-step version, with exact settings, is the maintainer's [setup roadmap](setup-roadmap.md).

- [ ] License chosen (MIT or Apache-2.0, SRS 14.2) and `LICENSE` added
- [ ] Default branch `main`; `dev` created from it
- [ ] Settings → General → Pull Requests: **merge commits only** (squash and rebase off)
- [ ] Ruleset on `main`: PR required, status checks required, no force-push, no deletion, linear history **off**, 0 required approvals
- [ ] Ruleset on `dev`: no force-push, no deletion
- [ ] Settings → General → Features: Issues on, Wiki, Projects and Discussions off
- [ ] Repo public (Pages and branch rules need it on the Free plan)
- [ ] Settings → Pages → Source: GitHub Actions
- [ ] PyPI: pick a free project name, add a pending trusted publisher for `publish.yml` + environment `pypi` (it does not reserve the name until the first publish)
- [ ] Environment `pypi` with a required reviewer
- [ ] Private vulnerability reporting enabled
- [ ] Dependabot alerts and security updates enabled
- [ ] PR template and `dependabot.yml` (target `dev`) in place
- [ ] After the first image push: GHCR package set to public and linked to the repo

</details>

<details>
<summary><b>🚀 Release (each version)</b></summary>

- [ ] Every task of the tier ticked in the map, last phase PR merged
- [ ] Acceptance criteria for this release pass (SRS section 13)
- [ ] For risky releases: RC published and tested by at least one other person
- [ ] Release PR: click **Approve workflows to run**, then check the version and changelog read well
- [ ] Merge → `release.yml` starts `publish.yml` → approve its `pypi` environment
- [ ] Verify: `uvx tether-hub@X.Y.Z doctor`, `docker run ghcr.io/tether-org-ai/tether-ai:X.Y.Z`, website shows the new version
- [ ] Merge `main` back into `dev`
- [ ] Announce (README badge, social)

</details>

<details>
<summary><b>🧩 Phase pull request (dev → main)</b></summary>

- [ ] Title names the phase in plain text ("Tier 1 · Phase 2: Foundations"), not a Conventional Commit
- [ ] Every commit is one task with a Conventional message (`commits.yml` checks it)
- [ ] The phase's tasks are ticked in the map, and requirement IDs are listed
- [ ] Tests added or updated
- [ ] Docs updated in `docs/`
- [ ] Screenshots for UI changes
- [ ] No real user data in fixtures

</details>

---

## 18. Glossary and references

| Term | Meaning |
|---|---|
| **Monorepo** | One repository for several related parts (here: backend, web app, docs, website) |
| **Wheel** | Python's built package format (`.whl`), installed without building |
| **Entry point** | A named hook in package metadata; used for commands and plug-ins |
| **Lock file** | Exact versions of every dependency (`uv.lock`, `pnpm-lock.yaml`) |
| **Multi-stage build** | A Dockerfile with throwaway build stages and a small final stage |
| **GHCR** | GitHub Container Registry, `ghcr.io` |
| **OIDC / trusted publishing** | A CI job proves its identity to PyPI with a short-lived token instead of a stored password |
| **Conventional Commits** | `type(scope): summary` commit messages that tools can read |
| **SemVer** | `MAJOR.MINOR.PATCH` versioning rules |
| **ADR** | Architecture Decision Record |
| **Diátaxis** | Docs split into tutorials, how-to guides, explanation and reference |
| **MCP** | Model Context Protocol: a standard way to give AI agents tools and data |
| **Skill** | A folder with `SKILL.md` instructions an AI agent loads for a specific job |
| **SBOM** | Software Bill of Materials: the list of everything inside an artifact |

**Further reading** (official docs):
[uv](https://docs.astral.sh/uv/) ·
[Python packaging guide](https://packaging.python.org/) ·
[FastAPI](https://fastapi.tiangolo.com/) ·
[Starlight](https://starlight.astro.build/) ·
[GitHub Actions](https://docs.github.com/actions) ·
[release-please](https://github.com/googleapis/release-please) ·
[Conventional Commits](https://www.conventionalcommits.org/) ·
[Semantic Versioning](https://semver.org/) ·
[PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/) ·
[Docker multi-stage builds](https://docs.docker.com/build/building/multi-stage/) ·
[Diátaxis](https://diataxis.fr/) ·
[OpenSSF Scorecard](https://securityscorecards.dev/) ·
[Model Context Protocol](https://modelcontextprotocol.io/)

<p align="center"><sub>This handbook is a living document. Change it through a pull request like any other file.</sub></p>
