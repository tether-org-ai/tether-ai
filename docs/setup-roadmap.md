# Tether.ai Setup Roadmap (maintainer)

<p align="center">
  <img src="design/brand/logo/svg/tether-mark.svg" alt="Tether.ai logo" width="96">
</p>

This is **your** list: the manual setup only you can do, because it needs your accounts, your settings or your judgment. Claude does the coding and writes every file (workflows, `dependabot.yml`, `pyproject.toml`…); this list makes the accounts and settings ready for those files.

- Do the steps **in order**. Each phase says *when* it's needed.
- Tick each box as you go (edit this file, or tell Claude to tick it in a commit).
- **🔔 Tell Claude** marks a step Claude is waiting for.
- Exact menus can move a little as GitHub and PyPI change their UI; the setting names stay the same.

| Phase | What | When | Time |
|---|---|---|---|
| 0 | Decisions | Before anything | 15 min |
| 1 | Your machine (host tools for the Docker dev stack) | Before anything | 15 min |
| 2 | GitHub organization | Before Tier 0 | 10 min |
| 3 | GitHub repository | Before Tier 0 | 20 min |
| 4 | Security and Dependabot | Before Tier 0 | 10 min |
| 5 | GitHub Pages | Before Tier 0 | 5 min |
| 6 | PyPI | Before Tier 0 ends | 15 min |
| 7 | Release environment | Before Tier 0 ends | 5 min |
| 8 | After the first CI run | During Tier 0 | 10 min |
| 9 | Coding agents and sample sessions | Before Tier 2 (format spike) | 1–2 h |
| 10 | First release | End of the last tier | 30 min |

---

> [!NOTE]
> **Done with `gh` on 14 December 2026:** every ticked box in phases 2 to 8. Still yours: two-factor authentication and public packages for the org (phase 2), the social preview image (phase 3), and the PyPI account and pending publisher (phase 6).

## Phase 0 · Decisions

These change file contents, so Claude needs them first.

- [x] **License:** MIT (decided 14 December 2026).
- [x] **PyPI name:** `tether-hub` (decided 14 December 2026; `tether-ai` is taken).
- [x] **Command name:** `tether`, with `tether-hub` as an alias (decided 14 December 2026).
- [x] **Visibility:** public (decided 14 December 2026).
- [ ] 🔔 **Tell Claude** the four answers.

## Phase 1 · Your machine

We run the app **in Docker containers** with the code mounted for live reload (handbook chapter 6), so Python, Node, uv and pnpm are **not** installed on your machine. You only need what runs on the host.

- [ ] Install the host tools and check each one answers:

  | Tool | Why | Check |
  |---|---|---|
  | git | Clone, commit, push | `git --version` |
  | Docker Engine with the Compose plugin (or Docker Desktop) | Runs the dev stack | `docker compose version`, and `docker run --rm hello-world` **without** `sudo` (add yourself to the `docker` group, then log out and in) |
  | make | Short commands (`make dev`, `make test`) | `make --version` |
  | GitHub CLI | Claude opens pull requests with it | `gh --version` |
  | Any editor | Editing the mounted code | — |

- [ ] Sign in the GitHub CLI: `gh auth login` (GitHub.com, SSH). Then `gh auth status` must show you logged in.
- [ ] Turn on two-factor authentication on your GitHub account if it's not already on (Settings → Password and authentication).
- [ ] Later, once Claude has pushed the dev stack (Tier 0): run `make setup` once, then `make dev`, and open `http://localhost:5173`. Edit any file and watch the page update.

## Phase 2 · GitHub organization (`tether-org-ai`)

Org page → **Settings**:

- [ ] **Authentication security:** require two-factor authentication for members.
- [x] **Actions → General → Workflow permissions:** "Read repository contents and packages permissions", and tick **"Allow GitHub Actions to create and approve pull requests"**. release-please needs this to open its release PR.
- [ ] **Packages:** allow members to create **public** packages (for the Docker image on GHCR).
- [x] **Delete the unused `tether-website` repo:** repo → Settings → Danger Zone → Delete this repository.

## Phase 3 · GitHub repository (`tether-org-ai/tether-ai`)

Repo page → **Settings → General**:

- [x] **Danger Zone → Change visibility → Public.**
- [x] **About** (gear icon on the repo home page): description "One place to manage sessions, MCP servers and skills across your coding agents", website `https://tether-org-ai.github.io/tether-ai/`, topics `claude-code`, `codex`, `mcp`, `ai-agents`, `developer-tools`.
- [ ] **Social preview:** upload `docs/design/brand/logo/png/social/github-social-preview-1280x640.png` (Settings → General → Social preview).
- [x] **Features:** **Issues** on (for bug reports and ideas); **Wiki**, **Projects** and **Discussions** off.
- [x] **Pull Requests:**
  - [x] Tick **Allow merge commits**, default message "Default message".
  - [x] Untick **Allow squash merging** and **Allow rebase merging**.
  - [x] **Untick "Automatically delete head branches"**. If it stays on, GitHub deletes `dev` after every merge.
  - [x] Leave "Always suggest updating pull request branches" and "Allow auto-merge" off.
- [x] **Default branch:** `main`.
- [x] **Create the `dev` branch:** on the repo home page, branch menu → type `dev` → "Create branch dev from main".

**Settings → Rules → Rulesets → New branch ruleset:**

- [x] Ruleset **`main`**, enforcement **Active**, target **Include default branch**:
  - [x] Restrict deletions
  - [x] Block force pushes
  - [x] Require a pull request before merging, **required approvals 0**, allowed merge methods **Merge** only. (Claude opens PRs from your account and GitHub doesn't let you approve your own PR, so 1 approval would block every merge.)
  - [x] Leave **Require linear history off**. Merge commits aren't linear.
  - [x] Status checks: leave for Phase 8. They can only be picked after CI has run once.
- [x] Ruleset **`dev`**, enforcement **Active**, target branch `dev`:
  - [x] Restrict deletions
  - [x] Block force pushes

**Settings → Actions → General:**

- [x] Actions permissions: **Allow all actions and reusable workflows**. Claude pins every action to a commit SHA in the workflow files.
- [x] Workflow permissions: **read only**, and tick **Allow GitHub Actions to create and approve pull requests**.
- [x] 🔔 **Tell Claude** the repo is ready. Claude pushes the first commits to `dev`.

## Phase 4 · Security and Dependabot

Repo → **Settings → Advanced Security** (called "Code security" on some accounts):

- [x] **Private vulnerability reporting:** Enable. People can report security bugs privately without Issues.
- [x] **Dependabot alerts:** Enable.
- [x] **Dependabot security updates: leave off.** Their PRs always go to `main`, which would skip `dev`. Claude's `dependabot.yml` sends weekly *version* updates to `dev` instead, and those also fix vulnerable versions.
- [x] **Secret scanning** and **Push protection:** Enable. A commit containing a token is then blocked.
- [x] **Code scanning:** leave the "default setup" **off**. Claude adds a CodeQL workflow ("advanced setup"); having both makes them conflict.

## Phase 5 · GitHub Pages

- [x] Repo → **Settings → Pages → Build and deployment → Source: GitHub Actions.** GitHub creates the `github-pages` environment by itself.
- [x] Nothing else now. The site goes live at `https://tether-org-ai.github.io/tether-ai/` on the first `docs.yml` manual run or the first release.

## Phase 6 · PyPI

- [x] Create an account at `https://pypi.org/account/register/` and turn on two-factor authentication (PyPI requires it to publish).
- [x] Create a **pending trusted publisher**: Account → **Publishing** → GitHub tab:

  | Field | Value |
  |---|---|
  | PyPI project name | `tether-hub` |
  | Owner | `tether-org-ai` |
  | Repository name | `tether-ai` |
  | Workflow name | `publish.yml` |
  | Environment name | `pypi` |

- [ ] Optional: repeat the same steps on `https://test.pypi.org` to rehearse a release without touching the real index.

> [!WARNING]
> A pending publisher **does not reserve the name**. If someone registers it before our first publish, the publisher is invalidated and you redo this step with a new name. That's one reason to reach v0.1.0 quickly.

No API token is needed: PyPI trusts our `publish.yml` through OIDC. It is `publish.yml`, not `release.yml`: PyPI refuses a reusable workflow as a trusted publisher, so the publish steps live in their own top-level workflow, which `release.yml` starts once release-please has made the release.

## Phase 7 · Release environment

Repo → **Settings → Environments → New environment** → `pypi`:

- [x] **Required reviewers:** add yourself. Every PyPI publish then waits for your click.
- [x] Leave **Prevent self-review** unticked (you're the only reviewer).
- [x] **Deployment branches and tags:** Selected branches → add `main`.

That is why `publish.yml` always runs on `main` and checks the release tag out inside its jobs, after checking that the tag's commit is on `main`.

## Phase 8 · After the first CI run

Claude pushes the workflows during Tier 0 and opens the first PR. Once its checks have run once:

- [x] Edit the **`main` ruleset → Require status checks to pass:** add the checks from `ci.yml`, `commits.yml` and `codeql.yml` that appear in the search box. Leave "Require branches to be up to date before merging" **off**, to avoid extra syncs.
- [x] Review and merge the PR with **Create a merge commit**.
- [x] 🔔 **Tell Claude** it's merged.

## Phase 9 · Coding agents and sample sessions

Claude needs real files from each agent to learn their formats (the "format spike"). Use a throwaway project folder with no secrets in it, for example `~/tether-sandbox`.

- [ ] Install and sign in to each agent:
  - [ ] Claude Code (CLI)
  - [ ] Claude Desktop (use its Code tab too)
  - [ ] Codex CLI
  - [ ] Codex desktop app
  - [ ] OpenCode
  - [ ] Cursor
  - [ ] Antigravity
  - [ ] GitHub Copilot CLI (`copilot`, not installed yet) and the Copilot Chat extension in VS Code (installed)
- [ ] In each agent, inside `~/tether-sandbox`:
  - [ ] Create **2–3 sessions**: one short chat, one where the agent edits a file and runs a command, and one that you resume once.
  - [ ] Add **one MCP server** (any harmless one, e.g. a filesystem server limited to the sandbox).
  - [ ] Add **one skill or rule** where the agent supports it.
- [ ] For Codex, start one session in the CLI and one in the desktop app, and note whether each app lists the other's session.
- [ ] Write down each agent's **version** (Help → About, or `--version`).
- [ ] The exact steps and prompts are in [`formats/test-sessions.md`](formats/test-sessions.md).
- [ ] 🔔 **Tell Claude** the versions and that the sessions exist. Claude reads them, then writes scrubbed fixtures (no real content leaves your machine).

## Phase 10 · First release (v0.1.0)

When the last tier is merged, release-please opens a PR named `chore(main): release 0.1.0`.

- [x] On that PR, click **Approve workflows to run**. GitHub holds CI for PRs opened by the bot token.
- [x] Read the version and changelog, then merge with **Create a merge commit**.
- [x] Watch **Actions → release**: its `publish` job starts **Actions → publish** for the new tag. When that run's `pypi` job waits, click **Review deployments → Approve**. The image and the website are published only after PyPI took the wheel.
- [ ] If a publish fails halfway (say PyPI took the wheel and the image failed), re-run the failed jobs of that **publish** run, or start **publish** again from `main` with the same tag. PyPI skips the files it already has.
- [x] After the first image push: org → **Packages** → the image → **Package settings**:
  - [x] Change visibility to **Public**.
  - [x] Check it is linked to the `tether-ai` repo.
- [x] Check from a clean environment (no Python needed on your machine):
  - [x] `docker run --rm ghcr.io/astral-sh/uv:python3.12-bookworm-slim uvx tether-hub doctor` installs from PyPI and runs.
  - [x] `docker compose up -d` with the published compose file works.
  - [x] The website shows v0.1.0.
- [x] 🔔 **Tell Claude** the result. Claude syncs `dev` with `main` and starts the next tier.

---

<sub>Claude's side of the work (every task, file and commit) lives in the implementation map. This file only lists what needs you.</sub>
