# Tier 8 · Release v0.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship Tether.ai v0.1.0 (Claude adapter only): the wheel on PyPI, the image on GHCR, the docs site on GitHub Pages, all from one tag, with the acceptance tests AC-1 to AC-5, AC-12 and AC-15 passing against the real artefacts.

**Architecture:** The wheel is built once and is the only artefact: the image installs that wheel, and the acceptance tests run against that wheel (through `uvx`) and against that image (through Compose). `release.yml` only runs release-please and, when a release is created, dispatches `publish.yml`. `publish.yml` is a top-level workflow because PyPI refuses a reusable workflow as a trusted publisher, and it is dispatched (not triggered by the tag) because events made with `GITHUB_TOKEN` do not start other workflows, except `workflow_dispatch`. It runs build → PyPI (waits for your approval) → image and site, so nothing else is published for a version PyPI did not accept.

**Tech Stack:** GitHub Actions, `pypa/gh-action-pypi-publish`, Docker Buildx (amd64 + arm64), GHCR, Astro + Starlight + astro-mermaid + starlight-links-validator, Playwright (system Chrome), Python 3.12 (`pytest`, `tomllib`, PyYAML), `uv`, `pnpm`.

**Spec:** `docs/SDD.md` sections 18, 19 and 20.1 (M7, with the Claude-only scope note); `docs/SRS.md` section 11.2 (Docker) and the acceptance table (AC-1 to AC-5, AC-12, AC-15); `docs/engineering-handbook.md` sections 10 and 11; `docs/setup-roadmap.md` phases 6, 7 and 10.

## Global Constraints

- **Scope:** v0.1 ships with the Claude adapter only (SDD 20.1, 16 December 2026). AC-16 and every other agent move to 0.1.x. No doc may say v0.1 reads another agent.
- **PyPI:** project `tether-hub` (free today: `pypi.org/pypi/tether-hub/json` answers 404); trusted publisher registered with owner `tether-org-ai`, repository `tether-ai`, workflow `publish.yml`, environment `pypi`. No API token anywhere, ever. The `pypi` environment has required reviewer `yassermessahli` and deployment branches limited to `main`, so `publish.yml` is always dispatched with `--ref main` and checks the tag out inside the job.
- **Image:** `ghcr.io/tether-org-ai/tether-ai`, platforms `linux/amd64` and `linux/arm64`, tags `X.Y.Z`, `X.Y` and `latest`, label `org.opencontainers.image.source=https://github.com/tether-org-ai/tether-ai` (this links the package to the repo).
- **Container:** port `8765`, published on `127.0.0.1` only; `TETHER_CONTAINER=1`; data folder `/data` (`TETHER_HOME=/data`); agent folders mounted under `/host-home`, read-only in v0.1; the container runs as the host user (`TETHER_UID`, `TETHER_GID`, default 1000).
- **Site:** `https://tether-org-ai.github.io/tether-ai/` (Astro `site: https://tether-org-ai.github.io`, `base: /tether-ai`); the `github-pages` environment exists.
- **Actions** are pinned to a full commit SHA with the version in a trailing comment (the repo convention); look the SHA up with `gh api repos/<owner>/<repo>/git/ref/tags/<tag>` (dereference annotated tags).
- **Workflow:** work on `dev`, one Conventional Commit per task, one PR per phase merged with a merge commit, commit trailer `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Each task runs only its own tests; the full Python and web checks run once per phase before the phase PR. Never merge the release-please PR (#4) without the maintainer's explicit go.
- **Network:** the work pulls the base images `python:3.12-slim-bookworm`, `node:22-slim` and `ghcr.io/astral-sh/uv:python3.12-bookworm-slim`, reads GitHub tag metadata through `gh api`, and (task 8.5.5) pulls the published image and wheel. The maintainer's approval of this plan covers exactly these.

## Review Focus

1. **Re-running a publish after a partial failure** (PyPI accepted, the image failed): the re-run must not fail on "file already exists". Pinned by the `skip-existing: true` contract test (task 8.3.2) and by the dry run (8.5.3).
2. **A tag that disagrees with the code** (tag `v0.1.0` but `pyproject.toml` says 0.0.0, a stale `uv.lock`, or a tag not on `main`): the publish must refuse before building. Pinned by `tests/test_check_release_tag.py` (8.3.1).
3. **A container started as a user that is not in `/etc/passwd`, with an empty agents folder**: it must start, answer `/api/health`, own nothing as root, and report "no agents found" instead of failing. Pinned by `scripts/smoke_test_image.sh` (8.1.2).
4. **A moved or renamed doc**: the site build must fail on the broken link, not publish it. Pinned by `site/scripts/sync-docs.test.mjs` (8.2.1).
5. **AC-5 hashing that misses what matters** (dotfiles, symlinks, a file touched without a content change in a hidden folder): the hash walker must see them. Pinned by `web/accept/hash-tree.spec.ts` (8.4.3).

---

## File Structure

| Path | Responsibility |
|---|---|
| `docker/Dockerfile` | Runtime image that installs `dist/tether_hub-*.whl` |
| `docker/compose.yaml` | The sample Compose file users download |
| `scripts/smoke_test_image.sh` | Run an image as an unknown user on fixtures, check health, login, listing, ownership |
| `scripts/check_release_tag.py` | Refuse a publish whose tag, `pyproject.toml`, `uv.lock` or branch disagree |
| `scripts/accept.sh` | Start the server (`wheel`, `image` or `compose` mode) on the fixture home, run the acceptance suite, stop what it started |
| `.github/workflows/publish.yml` | build → PyPI → image + site; `workflow_dispatch` only; `dry_run` input |
| `.github/workflows/docs.yml` | Docs site check on PRs, manual publish |
| `.github/actions/build-site/action.yml` | Composite action shared by `docs.yml` and `publish.yml` |
| `site/` | Astro + Starlight site, `scripts/sync-docs.mjs` |
| `web/playwright.accept.config.ts`, `web/accept/*.spec.ts` | Acceptance suite, a pure client of a running server |
| `tests/test_workflows.py` | Structural contract tests for every workflow |
| `tests/test_docs.py` | The user docs name only real commands; the README agent table matches the scope |
| `docs/quick-start.md`, `docs/faq.md`, `docs/adapter-guide.md` | v0.1 user docs |

---

## Phase 8.0 · Clear the ground

### Task 8.0.1: Fixtures follow the platform's Claude Desktop layout (macOS CI green)

**Files:**
- Modify: `tests/conftest.py` (`fixture_home`)
- Test: `tests/test_isolation.py`; the failing macOS tests `tests/test_cli_extensions.py` and the doctor test are the proof

**Interfaces:**
- Produces: `fixture_home(*names: str, platform: str | None = None) -> Path`; `platform` defaults to `sys.platform`.

Cause (not yet run on macOS, so verify): `src/tether/adapters/claude/profiles.py:24` looks for Claude Desktop under `~/Library/Application Support/Claude` on `darwin`, while the fixtures hold the Linux layout `~/.config/Claude`. The product is right; the fixture install is not platform-aware.

- [ ] **Step 1: Write the failing test** `test_fixture_home_puts_claude_desktop_where_the_platform_keeps_it` in `tests/test_isolation.py`: `fixture_home("claude/2.1.339", platform="darwin")` leaves `Library/Application Support/Claude/claude-code-sessions` present and `.config/Claude` absent; the same call with `platform="linux"` is the reverse.
- [ ] **Step 2: Run it** — `pytest tests/test_isolation.py -k desktop_where -q --no-cov`. Expected: FAIL (`unexpected keyword argument 'platform'`).
- [ ] **Step 3: Implement** the `platform` parameter: after the copy, when the platform is `darwin`, move `.config/Claude` to `Library/Application Support/Claude`. Check `grep -rn "config/Claude" tests/fixtures/home/claude` for pointer files that embed the Linux path; if any, rewrite them in the same step so the adapter reads them.
- [ ] **Step 4: Run** the same test, then `pytest tests/test_isolation.py tests/test_cli_extensions.py -q --no-cov`. Expected: PASS.
- [ ] **Step 5: Commit** `test: install the Claude Desktop fixtures where the running platform keeps them`.
- [ ] **Step 6: Proof on macOS:** the informational `Python 3.12 on macos-latest` job on the phase PR turns green. Ledger the result; if it is still red, read its log and fix in this task before the phase PR is merged.

**Phase 8.0 closes with** the full Python check and a PR to `main`.

---

## Phase 8.1 · Docker image and Compose file

### Task 8.1.1: `TETHER_HOME_MAP`

**Files:**
- Modify: `src/tether/infra/settings.py`; the API model(s) that return a folder under the agents home (find them with `grep -rn "agents_home\|class .*Profile" src/tether/api src/tether/services`)
- Test: `tests/infra/test_settings.py` (create beside the existing settings tests if none), `tests/api/test_accounts.py`

**Interfaces:**
- Produces: `class HomeMap(NamedTuple): host: Path; container: Path` with `to_host(self, p: Path) -> Path` and `to_container(self, p: Path) -> Path`; `Settings.home_map: HomeMap | None` read from `TETHER_HOME_MAP="HOST=CONTAINER"`; `Settings.agents_home` precedence: `dev_home`, then `home_map.container`, then `Path.home()`.

- [ ] **Step 1: Write the failing tests** (names are the spec): `test_home_map_is_read_from_the_variable` (`"/home/me=/host-home"` gives host `/home/me`, container `/host-home`); `test_home_map_refuses_a_value_without_equals_or_with_a_relative_path` (the error names `TETHER_HOME_MAP`); `test_to_host_translates_paths_under_the_container_folder_and_leaves_others` (`/host-home/.claude` → `/home/me/.claude`; `/data/x` unchanged); `test_agents_home_is_the_container_side_when_a_map_is_set`; `test_dev_home_wins_over_the_map`; and an API test that a profile's folder is shown host-side when the map is set.
- [ ] **Step 2: Run** `pytest tests/infra/test_settings.py tests/api/test_accounts.py -q --no-cov`. Expected: FAIL.
- [ ] **Step 3: Implement** `HomeMap`, the field and its validator in `settings.py`, and apply `to_host` where the API builds a profile's folder field. Paths that already are host paths (the `cwd` inside session records) are never translated.
- [ ] **Step 4: Run** the same command plus `pytest tests/test_openapi_export.py -q --no-cov` if the schema changed, and `uv run tether dev export-openapi --check`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(settings): TETHER_HOME_MAP shows host paths for folders read inside a container`.

### Task 8.1.2: Image, sample Compose file and image smoke test

**Files:**
- Create: `docker/Dockerfile`, `docker/compose.yaml`, `scripts/smoke_test_image.sh`
- Modify: `.dockerignore` (keep `dist/*.whl`), `Makefile` (`image`, `image-test`), `docs/SDD.md` 19.3 (the snippet becomes the wheel-based Dockerfile), `docs/SRS.md` 11.2 (sample uses `TETHER_UID`, `TETHER_GID`, `/data`, read-only mounts)

**Interfaces:**
- Consumes: `Settings.home_map` (8.1.1); `TETHER_ADMIN_USERNAME` and `TETHER_ADMIN_PASSWORD_FILE` (exist); `/api/health`.
- Produces: `scripts/smoke_test_image.sh IMAGE` (exit 0 only after "image smoke test passed"); `make image` (builds the wheel, then `docker build -f docker/Dockerfile -t tether-ai:dev .`); `make image-test`.

Dockerfile constraints (the implementer writes it): context holds `dist/tether_hub-*.whl` and the build fails with a clear message when it does not; a build stage on `ghcr.io/astral-sh/uv:python3.12-bookworm-slim` installs the wheel into `/opt/venv`; the runtime stage is `python:3.12-slim-bookworm` with `/opt/venv`, `ENV PATH=/opt/venv/bin:$PATH TETHER_HOME=/data TETHER_CONTAINER=1 HOME=/tmp`, `/data` created mode `1777`, `EXPOSE 8765`, the source label, a `HEALTHCHECK` that calls `/api/health` with `urllib`, and `ENTRYPOINT ["tether","serve","--host","0.0.0.0","--no-browser"]`. No root-only paths at run time.

Compose constraints: service `tether`; `image: ${TETHER_IMAGE:-ghcr.io/tether-org-ai/tether-ai:latest}`; `user: "${TETHER_UID:-1000}:${TETHER_GID:-1000}"`; `ports: ["127.0.0.1:8765:8765"]`; `TETHER_HOME_MAP: "${HOME}=/host-home"`; volumes `${HOME}/.tether:/data` and, read-only, `${HOME}/.claude:/host-home/.claude:ro`, `${HOME}/.claude.json:/host-home/.claude.json:ro`, `${HOME}/.config/Claude:/host-home/.config/Claude:ro`; the macOS line for Claude Desktop (`${HOME}/Library/Application Support/Claude`) present but commented; the other agents' lines present but commented with "0.1.x"; the unattended-admin Docker secret shown commented; a header comment tells the user to `mkdir -p ~/.tether` first (Docker would create it as root).

- [ ] **Step 1: Write the smoke script first** so it fails with "no image": it copies `tests/fixtures/home/claude/2.1.339` to a temp home, makes a temp data dir and a password file, runs the image with `--user 12345:12345`, `TETHER_HOME_MAP`, the unattended-admin variables and both folders mounted; waits until Docker reports `healthy`; asserts `/api/health` returns `ok` and the wheel's version; signs in with the same routes as `tests/api/test_login.py` and asserts the session count equals the transcripts `find` counts on disk; asserts every file in the data dir is owned by uid 12345; then restarts with an empty home and asserts `/api/system/status` answers 200 and reports no agents (Review Focus 3).
- [ ] **Step 2: Run** `make image-test` before the Dockerfile exists. Expected: FAIL (image not found).
- [ ] **Step 3: Write the Dockerfile and the compose file**, then `make image`.
- [ ] **Step 4: Run** `make image-test`. Expected: `image smoke test passed`.
- [ ] **Step 5: Validate the sample file:** `docker compose -f docker/compose.yaml config` exits 0 with `TETHER_IMAGE=tether-ai:dev`.
- [ ] **Step 6: Commit** `feat(docker): image from the wheel, sample compose file and image smoke test`.

**Phase 8.1 closes with** the full Python check and a PR.

---

## Phase 8.2 · Docs site

### Task 8.2.1: Starlight site and the docs sync

**Files:**
- Create: `site/package.json`, `site/pnpm-lock.yaml`, `site/astro.config.mjs`, `site/tsconfig.json`, `site/src/content.config.ts`, `site/src/pages/index.astro`, `site/scripts/sync-docs.mjs`, `site/scripts/sync-docs.test.mjs`
- Modify: `.gitignore` (`site/src/content/docs/`, `site/dist/`, `site/.astro/`), `.github/dependabot.yml` (npm, `/site`)

**Interfaces:**
- Produces: `syncDocs({ docsRoot, outDir, repoUrl }): { pages: string[] }` and `rewriteLink(href, fromFile, known): string`, both exported from `sync-docs.mjs`; `pnpm --dir site build` = sync, then `astro build` with `starlight-links-validator`; `pnpm --dir site test` = `node --test`.

Rules: sources are `docs/**/*.md` minus `docs/superpowers/` and `docs/design/`, plus `CONTRIBUTING.md`, `SECURITY.md` and `CHANGELOG.md` when present. Front matter `title` comes from the first `# H1`. A link to a synced file becomes a site path (`./SDD.md` → `../sdd/`); a link to a file outside the synced set becomes `https://github.com/tether-org-ai/tether-ai/blob/main/<path>`; fragments are kept; absolute URLs are untouched; a link to a file that does not exist throws an error naming the file and the link (Review Focus 4). Images referenced by a synced page are copied next to it. Sidebar: Start here (quick start, FAQ), Reference (SRS, SDD), Agent formats (`formats/*`), Contributing (handbook, adapter guide, CONTRIBUTING). `make docs` (already in the Makefile) must serve it.

- [ ] **Step 1: Write `sync-docs.test.mjs`** with: `title comes from the first H1`; `a link to a sibling doc becomes a site path`; `a link outside docs becomes a GitHub URL`; `a fragment is kept`; `an absolute URL is untouched`; `a link to a missing file throws and names it`; `docs/superpowers and docs/design are not copied`; `running twice gives the same files`.
- [ ] **Step 2: Run** `pnpm --dir site test` in the tools container. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `sync-docs.mjs`, then the Astro project files (Starlight config: title `Tether.ai`, `site`, `base`, the mermaid integration, the validator, logo `docs/design/brand/logo/svg/tether-mark.svg` copied to `site/public/`).
- [ ] **Step 4: Run** `pnpm --dir site test`. Expected: PASS.
- [ ] **Step 5: Build** `pnpm --dir site build`. The validator will report existing broken links in the old docs; fix each in the doc. Expected: `site/dist/index.html` and `site/dist/sdd/index.html` exist and the build exits 0.
- [ ] **Step 6: Commit** `feat(site): Astro Starlight site built from docs/`.

### Task 8.2.2: v0.1 user docs

**Files:**
- Create: `docs/quick-start.md`, `docs/faq.md`, `docs/adapter-guide.md`, `tests/test_docs.py`
- Modify: the sidebar in `site/astro.config.mjs`

**Interfaces:**
- Produces: `test_every_tether_command_in_the_user_docs_exists` (collects each shell line starting with `tether ` or `uvx tether-hub` from the fenced `bash` blocks of the three files, runs it through Typer's `CliRunner` with `--help` appended, asserts exit 0).

Content: **Quick start** (the four ways to run it from SDD 19.1 and 19.3 with the real commands, the first-run setup URL and one-time code, what the screens show, "v0.1 reads Claude Code and Claude Desktop; other agents follow in 0.1.x"). **FAQ** (at least ten questions: privacy, read-only in v0.1, data folder `~/.tether`, forgotten password `tether admin reset-password`, which agents, Linux and macOS only, Docker user ids, exposing it on a network, how to report a bug). **Adapter guide (draft)**: how an adapter is built (the `tether.adapters` entry-point group, the SDK in `src/tether/adapters/sdk/`, fixtures with `tether dev scrub`, the contract suite, version gating), written from SDD section 9 and the code.

- [ ] **Step 1: Write `tests/test_docs.py`**. Expected: FAIL (files missing).
- [ ] **Step 2: Write the three documents**, reading the CLI's `--help` for every command shown.
- [ ] **Step 3: Run** `pytest tests/test_docs.py -q --no-cov`. Expected: PASS. Then `pnpm --dir site build`. Expected: exit 0.
- [ ] **Step 4: Commit** `docs: quick start, FAQ and adapter guide draft for v0.1`.

### Task 8.2.3: `docs.yml` and the shared site build action

**Files:**
- Create: `.github/workflows/docs.yml`, `.github/actions/build-site/action.yml`
- Test: `tests/test_workflows.py` (created here; later tasks extend it)

**Interfaces:**
- Produces: composite action `./.github/actions/build-site` (steps: setup-node 24, `corepack enable`, `pnpm --dir site install --frozen-lockfile`, `pnpm --dir site build`, `actions/upload-pages-artifact` with `path: site/dist`); `docs.yml` triggers `pull_request` on `docs/**`, `site/**`, `CONTRIBUTING.md`, `SECURITY.md` (build and check, no deploy) and `workflow_dispatch` with input `ref` (default: the latest release tag, read with `gh release view --json tagName`) which builds and deploys with `environment: github-pages`, `permissions: pages: write, id-token: write`.
- Produces in `tests/test_workflows.py`: helper `load(name) -> dict` and `test_every_action_is_pinned_to_a_full_sha` over all files in `.github/workflows` and `.github/actions` (local `./` actions excepted).

- [ ] **Step 1: Write the tests**: the pin test, and `test_docs_workflow_deploys_only_from_a_manual_run` (the deploy job's `if` requires `workflow_dispatch`; the PR build job has no `pages: write`).
- [ ] **Step 2: Run** `pytest tests/test_workflows.py -q --no-cov`. Expected: FAIL.
- [ ] **Step 3: Write** the composite action and `docs.yml`.
- [ ] **Step 4: Run** the tests and `pre-commit run actionlint --files .github/workflows/docs.yml .github/actions/build-site/action.yml`. Expected: PASS.
- [ ] **Step 5: Commit** `ci: docs workflow and shared site build action`.

**Phase 8.2 closes with** the full Python and web checks and a PR. The site is not deployed before the release: the PR build proves it builds, and the first deploy is the one in `publish.yml` (a manual `docs.yml` run before v0.1 would publish unreleased docs).

---

## Phase 8.3 · Publish jobs

### Task 8.3.1: `scripts/check_release_tag.py`

**Files:**
- Create: `scripts/check_release_tag.py`, `tests/test_check_release_tag.py`

**Interfaces:**
- Produces: `check_release(tag: str, pyproject: Path, lock: Path, *, on_main: bool) -> str` returns the version or raises `ReleaseError(message: str)`; a CLI `python scripts/check_release_tag.py vX.Y.Z` that computes `on_main` with `git merge-base --is-ancestor <tag> origin/main`, prints the version to stdout and exits 1 with the message on stderr when refused.

Rules: tag matches `^v\d+\.\d+\.\d+$` (no release candidates in v0.1); the `pyproject.toml` version equals the tag without `v`; the `tether-hub` entry in `uv.lock` has the same version; `on_main` is true.

- [ ] **Step 1: Write the tests**: `test_a_matching_tag_returns_the_version`; `test_a_tag_without_v_or_with_a_suffix_is_refused`; `test_a_pyproject_version_that_differs_is_refused`; `test_a_stale_lock_file_is_refused`; `test_a_tag_that_is_not_on_main_is_refused` (Review Focus 2).
- [ ] **Step 2: Run** `pytest tests/test_check_release_tag.py -q --no-cov`. Expected: FAIL.
- [ ] **Step 3: Implement** it with `tomllib`; follow how `scripts/check_commits.py` is imported by its test.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** `ci: refuse a publish whose tag, version, lock file or branch disagree`.

### Task 8.3.2: `publish.yml`

**Files:**
- Create: `.github/workflows/publish.yml`
- Test: `tests/test_workflows.py`

**Interfaces:**
- Consumes: `scripts/check_release_tag.py` (8.3.1), `./.github/actions/build-site` (8.2.3), `scripts/smoke_test_wheel.sh`, `scripts/smoke_test_image.sh`, `docker/Dockerfile`.
- Produces: workflow `publish` with `on: workflow_dispatch` only, inputs `tag` (string, required) and `dry_run` (boolean, default false); workflow `permissions: {}`; `concurrency: publish` without cancelling.

Jobs: `guard` (checkout `main` with full history; unless `dry_run`, run the tag check; output `version`). `build` (needs `guard`; checkout the tag, or `main` on a dry run; build the web app and the wheel; run `scripts/smoke_test_wheel.sh`; upload artifact `dist`). `pypi` (needs `build`; skipped on a dry run; `environment: pypi`; `permissions: id-token: write` and nothing else; exactly two steps: download `dist`, then `pypa/gh-action-pypi-publish` with `skip-existing: true`, no token). `image` (needs `build` and `pypi`; runs when `pypi` succeeded, or on a dry run; downloads `dist` into the build context; QEMU, Buildx, login to `ghcr.io` with `GITHUB_TOKEN`; builds amd64 with `load: true` and runs `scripts/smoke_test_image.sh`; then builds and pushes `linux/amd64,linux/arm64` tagged `X.Y.Z`, `X.Y` and `latest` (no push on a dry run); `actions/attest-build-provenance` with push to the registry; job permissions `contents: read, packages: write, id-token: write, attestations: write`). `site` (same `needs` and condition; checkout the tag; `build-site`; `deploy-pages` unless a dry run; `environment: github-pages`).

- [ ] **Step 1: Write the contract tests** in `tests/test_workflows.py`: `test_publish_runs_only_when_dispatched`; `test_only_the_pypi_job_uses_the_pypi_action_and_it_has_two_steps_and_the_pypi_environment`; `test_the_pypi_job_is_the_only_one_holding_nothing_but_id_token_write`; `test_pypi_uploads_skip_files_that_already_exist` (Review Focus 1); `test_no_workflow_mentions_a_pypi_token_or_a_secret_other_than_github_token`; `test_image_and_site_wait_for_pypi`; `test_a_dry_run_never_pushes_or_deploys` (every push, deploy and publish step carries `inputs.dry_run` in its condition or inputs).
- [ ] **Step 2: Run** `pytest tests/test_workflows.py -q --no-cov`. Expected: FAIL (`publish.yml` missing).
- [ ] **Step 3: Write `publish.yml`**, pinning each action by SHA.
- [ ] **Step 4: Run** the tests and `pre-commit run actionlint --files .github/workflows/publish.yml`. Expected: PASS.
- [ ] **Step 5: Commit** `ci: publish workflow (PyPI, image, site) dispatched by the release`.

### Task 8.3.3: `release.yml` dispatches the publish, and release-please keeps `uv.lock` in step

**Files:**
- Modify: `.github/workflows/release.yml`, `.github/release-please-config.json`, `docs/setup-roadmap.md` (phase 6 table: workflow `publish.yml`; phases 7 and 10 wording), `docs/SDD.md` 18.2 (`release.yml` row and a new `publish.yml` row), `docs/engineering-handbook.md` section 10.2 (the sample becomes: `release.yml` dispatches the top-level `publish.yml`, with the reason)
- Test: `tests/test_workflows.py`

**Interfaces:**
- Consumes: workflow `publish` and its inputs (8.3.2).
- Produces: job `publish` in `release.yml` (`needs: release-please`, `if: needs.release-please.outputs.created == 'true'`, `permissions: actions: write`, one step: `gh workflow run publish.yml --ref main -f tag="$TAG"` with `GH_TOKEN: ${{ github.token }}`); a `extra-files` entry in the release-please config of type `toml` for `uv.lock` with jsonpath `$.package[?(@.name=='tether-hub')].version`.

Why the lock entry: a version bump to 0.1.0 makes `uv.lock` stale (checked in a scratch copy: `uv lock --check` answers "Package `tether-hub` has version `0.1.0`, but the lockfile records `0.0.0`"), so the release PR's CI (`uv sync --locked`) would fail.

- [ ] **Step 1: Write the tests**: `test_release_dispatches_publish_from_main_with_the_tag`; `test_the_release_config_updates_the_lock_file_entry` and `test_the_release_config_points_at_the_one_tether_hub_entry_in_uv_lock` (parses `uv.lock` with `tomllib`, expects exactly one `tether-hub` package).
- [ ] **Step 2: Run** `pytest tests/test_workflows.py -q --no-cov`. Expected: FAIL.
- [ ] **Step 3: Edit** `release.yml`, the config and the four docs.
- [ ] **Step 4: Run** the tests, actionlint on `release.yml`, and `python -c "import json,sys; json.load(open('.github/release-please-config.json'))"`. Expected: PASS.
- [ ] **Step 5: Commit** `ci: release dispatches the publish workflow and bumps uv.lock`.
- [ ] **Step 6: Proof (after the phase PR merges):** open the updated release PR (#4) and check its diff contains `uv.lock` at `0.1.0`. If it does not, fix the jsonpath in a follow-up commit before 8.5.

**Phase 8.3 closes with** the full Python check and a PR. `publish.yml` only becomes dispatchable once it is on `main`.

---

## Phase 8.4 · Acceptance tests

### Task 8.4.1: Acceptance harness and AC-1

**Files:**
- Create: `scripts/accept.sh`, `web/playwright.accept.config.ts`, `web/accept/helpers.ts`, `web/accept/ac1-sessions.spec.ts`
- Modify: `Makefile` (`accept`), `web/package.json` (`test:accept`), `.gitignore`

**Interfaces:**
- Produces: `scripts/accept.sh <wheel|image|compose> [WHEEL_OR_IMAGE]`: builds a temp fixture home from `tests/fixtures/home/claude/2.1.339` and a temp data dir; starts the server in that mode and a second one with an empty data dir for AC-15; exports `TETHER_E2E_URL`, `TETHER_E2E_FRESH_URL`, `TETHER_E2E_SETUP_URL` (the `/setup?code=` link parsed from each server's log), `TETHER_E2E_HOME`, `TETHER_E2E_DATA`, `TETHER_E2E_CLI` (the command prefix that runs `tether` against the same data: `uvx --from <wheel> tether` or `docker exec <container> tether`) and `TETHER_E2E_PASSWORD` (generated per run, never printed); runs `pnpm --dir web exec playwright test -c playwright.accept.config.ts`; always stops only what it started.
- Produces in `helpers.ts`: `signIn(page)`, `diskSessionCount(home): number` (independent `.jsonl` count under `.claude/projects/*/`), `listedSessions(page): Promise<Row[]>`.
- `make accept` runs `make build image` then `scripts/accept.sh image tether-ai:dev` (the host has no Python or uv); CI uses `wheel` mode.

- [ ] **Step 1: Write `ac1-sessions.spec.ts`**: after setup and sign-in, `/sessions` lists exactly `diskSessionCount()` sessions; every row shows the agent Claude; every row's account is one of the labels on `/accounts`.
- [ ] **Step 2: Run** `pnpm --dir web exec playwright test -c playwright.accept.config.ts ac1` with no server running (the config does not exist yet). Expected: FAIL (config not found).
- [ ] **Step 3: Write `accept.sh`, the config and the helpers**; the config uses `channel: chrome`, `workers: 1`, `outputDir: test-results/accept` and the trace on first retry.
- [ ] **Step 4: Run** `make accept`. Expected: AC-1 passes (1 passed), then the server container is gone (`docker ps` shows none of ours).
- [ ] **Step 5: Commit** `test(accept): harness over the real artefact, and AC-1`.

### Task 8.4.2: AC-2, AC-3 and AC-4

**Files:**
- Create: `web/accept/ac2-search.spec.ts`, `web/accept/ac3-export.spec.ts`, `web/accept/ac4-matrix.spec.ts`, `web/accept/fixture-facts.ts`

**Interfaces:**
- Consumes: `signIn`, `diskSessionCount` (8.4.1).
- Produces: `fixture-facts.ts` exporting `UNIQUE_PHRASE` and its session id, `SECRET_VALUE`, `SKILL_NAME`, `MCP_SERVER`. Each is found by reading the fixture (`grep -c` proves the phrase occurs in one message only) and the file's header comment says how it was found.

- [ ] **Step 1: Write the three specs.** AC-2: searching `UNIQUE_PHRASE` puts its session first; the API answers in under 500 ms on a warm index; opening the result scrolls to and highlights the matching message (`mark` visible, inside the viewport). AC-3: export three sessions to Markdown through the viewer; each file contains every user and assistant text part of its transcript, in order, checked against an independent reader of the `.jsonl` in the spec. AC-4: the skill and the MCP server appear in the right cells of `/skills` and `/mcp`; `SECRET_VALUE` appears nowhere in either page's text until the reveal control is used, and hides again after.
- [ ] **Step 2: Run** `make accept`. Expected: FAIL for a spec only if the app is wrong; any failure is investigated as a possible product bug, not patched in the test.
- [ ] **Step 3: Fix** whatever the specs show is wrong in the app (each fix its own commit with its own test).
- [ ] **Step 4: Run** `make accept`. Expected: AC-1 to AC-4 passed.
- [ ] **Step 5: Commit** `test(accept): AC-2 search, AC-3 export, AC-4 matrices`.

### Task 8.4.3: AC-5 and AC-15

**Files:**
- Create: `web/accept/hash-tree.ts`, `web/accept/hash-tree.spec.ts`, `web/accept/ac5-readonly.spec.ts`, `web/accept/ac15-auth.spec.ts`

**Interfaces:**
- Produces: `hashTree(root: string): Promise<Map<string, string>>` (relative path to digest; includes dotfiles and hidden folders; a symlink is hashed by its target string, never followed; a file's mode is part of its digest).

- [ ] **Step 1: Write `hash-tree.spec.ts`** (Review Focus 5): `a change in a hidden file is seen`; `a changed symlink target is seen`; `an untouched tree gives the same map twice`; `a new empty folder is seen`.
- [ ] **Step 2: Run** `pnpm --dir web exec playwright test -c playwright.accept.config.ts hash-tree`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `hashTree`.** Run the same command. Expected: PASS.
- [ ] **Step 4: Write `ac5-readonly.spec.ts`**: hash `TETHER_E2E_HOME`, visit every screen (sessions, a viewer, search with a query, skills and one skill, MCP and one server, accounts, history, settings, the command palette), export a session, trigger a rescan, hash again; the maps are equal, and `index.db` in `TETHER_E2E_DATA` did change (so the test watched the right place).
- [ ] **Step 5: Write `ac15-auth.spec.ts`** against `TETHER_E2E_FRESH_URL`: setup without the code is refused; with the code the admin is created and the app opens; every route in `web/openapi.json` except health, setup and sign-in answers 401 signed out; five wrong passwords answer 401 and the sixth waits (status and `Retry-After` as in `tests/api/test_security_suite.py::test_ac15…`); `TETHER_E2E_CLI admin reset-password` (passing the new password the way `tests/test_cli_admin.py` does) ends the old session, refuses the old password and accepts the new one.
- [ ] **Step 6: Run** `make accept`. Expected: AC-1 to AC-5 and AC-15 passed.
- [ ] **Step 7: Commit** `test(accept): AC-5 nothing written to agent folders, AC-15 sign-in rules`.

### Task 8.4.4: AC-12, the same listing through Docker Compose

**Files:**
- Create: `web/accept/ac12-compose.spec.ts`
- Modify: `web/accept/helpers.ts` (move the AC-1 assertions into `expectFixtureSessionsListed(page)`), `scripts/accept.sh` (`compose` mode), `Makefile` (`accept-compose`)

**Interfaces:**
- Consumes: `docker/compose.yaml` with `TETHER_IMAGE=tether-ai:dev` and `HOME` pointing at the temp fixture home (the sample uses `${HOME}`, so the test runs the sample file itself).
- Produces: `expectFixtureSessionsListed(page: Page): Promise<void>`.

- [ ] **Step 1: Write `ac12-compose.spec.ts`**: runs `expectFixtureSessionsListed`, then asserts every file under `TETHER_E2E_DATA` is owned by `process.getuid()`.
- [ ] **Step 2: Run** `make accept-compose` before the `compose` mode exists. Expected: FAIL.
- [ ] **Step 3: Add** `compose` mode (`docker compose -f docker/compose.yaml up -d`, wait for healthy, parse the setup URL from `docker compose logs tether`, always `down -v` at the end).
- [ ] **Step 4: Run** `make accept-compose`. Expected: 1 passed, no container left.
- [ ] **Step 5: Commit** `test(accept): AC-12, the fixture sessions through Docker Compose`.

### Task 8.4.5: CI runs the acceptance tests and macOS smoke

**Files:**
- Modify: `.github/workflows/ci.yml`, `tests/test_workflows.py`, `CONTRIBUTING.md` (how to run `make accept`)

**Interfaces:**
- Consumes: artifact `dist` from the existing `package` job; `scripts/accept.sh`; `scripts/smoke_test_image.sh`.
- Produces: jobs `accept` (name `Acceptance`; `needs: package`; downloads `dist`; `wheel` mode on `ubuntu-latest` with system Chrome; uploads `web/test-results/accept` on failure), `image` (name `Image`; `needs: package`; builds the image from `dist`, runs the image smoke test, then `compose` mode), `smoke-macos` (name `Wheel smoke on macOS`; informational like `python-macos`; runs `scripts/smoke_test_wheel.sh` on the downloaded wheel).

- [ ] **Step 1: Write the tests**: `test_ci_acceptance_and_image_jobs_wait_for_the_package_job`; `test_the_macos_smoke_job_is_informational` (it is not in the `python-ok` aggregate); the pin test already covers the new actions.
- [ ] **Step 2: Run** `pytest tests/test_workflows.py -q --no-cov`. Expected: FAIL.
- [ ] **Step 3: Edit** `ci.yml`.
- [ ] **Step 4: Run** the tests and actionlint on `ci.yml`. Expected: PASS.
- [ ] **Step 5: Commit** `ci: acceptance, image and macOS wheel smoke jobs`.
- [ ] **Step 6: Maintainer (🧑) after the first green run:** add the checks `Acceptance` and `Image` to the `main` ruleset's required checks (same way as phase 8 of the roadmap). `Wheel smoke on macOS` stays informational.

**Phase 8.4 closes with** the full Python and web checks, `make accept` and `make accept-compose` green locally, and a PR.

---

## Phase 8.5 · Release

### Task 8.5.1: Docs say what v0.1 is

**Files:**
- Modify: `README.md` (agent table: Claude "v0.1", the others "0.1.x"; the early-development warning becomes "v0.1 reads Claude Code and Claude Desktop; the other agents follow in 0.1.x"; quick start with the real commands and no "will work once published" note; status badge), `pyproject.toml` (`Development Status :: 3 - Alpha`), `docs/SRS.md` (new version entry through the `srs-change` process in 14.3: R1 scope is Claude, AC-16 moves to 0.1.x), `docs/implementation-map.md` (tick the tier, AC-16 deferred), `docs/setup-roadmap.md` (tick what is done)
- Test: `tests/test_docs.py`

- [ ] **Step 1: Write** `test_the_readme_marks_only_claude_as_read_in_v0_1` (parses the "Supported agents" table; every agent except Claude has `0.1.x` in the v0.1 column).
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Edit** the files above.
- [ ] **Step 4: Run** `pytest tests/test_docs.py -q --no-cov` and the lychee-style relative link check `pre-commit run --all-files`. Expected: PASS.
- [ ] **Step 5: Commit** `docs: v0.1 is Claude only, in the README, SRS and map`.

### Task 8.5.2: README screenshots (optional: cut it if time is short)

**Files:**
- Create: `web/accept/screenshots.spec.ts` (runs only with `TETHER_E2E_SCREENSHOTS=1`), `docs/images/*.png`
- Modify: `README.md`

- [ ] **Step 1: Write the spec**: after sign-in on the fixture home, saves sessions, viewer, search, skills matrix and MCP panel at 1440×900 into `docs/images/`, each under 300 KB.
- [ ] **Step 2: Run** `TETHER_E2E_SCREENSHOTS=1 make accept`. Expected: five PNGs exist, none above 300 KB, none showing anything but fixture data (look at each).
- [ ] **Step 3: Embed** three of them in the README. **Commit** `docs: screenshots from the fixture home`.

### Task 8.5.3: Dry run of the whole publish on `main`

Needs phases 8.1 to 8.4 merged, so that `publish.yml` is on `main`.

- [ ] **Step 1: Dispatch** `gh workflow run publish.yml --ref main -f tag=main -f dry_run=true`.
- [ ] **Step 2: Read the run once** when it should have finished (`gh run view <id>`), not polled. Expected: `guard`, `build`, `image` (both platforms) and `site` succeed; `pypi` is skipped; no image tag appeared in GHCR and no deployment in Pages.
- [ ] **Step 3: Fix** what it showed, one commit per fix, and dispatch again until clean.

### Task 8.5.4: 🧑 The release (maintainer)

- [ ] Confirm the PyPI page for `tether-hub` shows the pending publisher with workflow `publish.yml` and environment `pypi`.
- [ ] Merge the last phase PR. Open release PR #4: its diff must show `pyproject.toml` and `uv.lock` at `0.1.0` and a `CHANGELOG.md`. Click **Approve workflows to run** on it, wait for CI, merge it with **Create a merge commit**. (Only on the maintainer's explicit go.)
- [ ] Watch **Actions → release**, then the `publish` run it starts. When `pypi` waits, **Review deployments → Approve**.
- [ ] After the image push: org → **Packages** → the image → **Package settings** → visibility **Public**; check it is linked to the repo.
- [ ] Tell Claude the run's result.

### Task 8.5.5: Verify from a clean machine, then close the tier

- [ ] **Step 1: Check** `docker run --rm ghcr.io/astral-sh/uv:python3.12-bookworm-slim uvx tether-hub --version` prints `0.1.0`; the published `docker/compose.yaml` (raw URL on `main`) starts with `TETHER_IMAGE` unset and answers `/api/health`; the site shows v0.1.0.
- [ ] **Step 2: Sync** `dev` with `main` (`git merge origin/main`), tick the map and the roadmap, update the `v01-scope-claude-only` and `pypi-trusted-publisher` memory notes, and commit `docs: v0.1.0 released`.

---

## Out of scope for v0.1

The other agents' adapters, fixtures and format reports (3.2.1, 3.2.2, 3.3.1, 4.3 to 4.8) and AC-16; `nightly.yml` (benchmarks, real-agent job, Playwright on macOS, audits); release candidates; README GIFs; Windows; Homebrew; the write side (R2).
