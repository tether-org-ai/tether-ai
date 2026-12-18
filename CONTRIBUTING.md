# Contributing to Tether.ai

Thanks for your interest. This page explains how the project is organised and what a change needs before it is merged.

## Project status

Tether.ai is in early development. The requirements ([SRS](docs/SRS.md)), the design ([SDD](docs/SDD.md)) and the [agent format reports](docs/formats/README.md) are the reference for every change. If code and docs disagree, the docs are fixed first.

## Development setup

The app runs in containers with the code mounted for live reload, so you need only **git, Docker (with Compose), `make` and an editor** on your machine. No local Python or Node.js.

```bash
git clone https://github.com/tether-org-ai/tether-ai && cd tether-ai
git switch dev
make setup   # build the dev image, install dependencies, enable the git hooks
make dev     # API on :8765 and the web app on :5173, both reloading on save
```

The [engineering handbook](docs/engineering-handbook.md) (chapter 6) describes the dev stack, and `make help` lists every command.

### Acceptance tests

`make accept` runs the acceptance criteria of the [SRS](docs/SRS.md) (section 13) against the built image, on a copy of the fixture home, and `make accept-compose` runs AC-12 through the sample `docker/compose.yaml`. Unlike the rest of the setup, they run on your machine and need Node.js 24 or later with pnpm, Google Chrome, Python 3 and `curl` (`pnpm --dir web install` once). CI runs the same suite against the wheel: `scripts/accept.sh wheel`, which also needs [uv](https://docs.astral.sh/uv/).

## Branches

| Branch | Purpose |
|---|---|
| `dev` | All development. Commits land here directly; there are no feature branches. |
| `main` | Released history. It only receives pull requests from `dev` (one per phase) and release-please's release pull request. |

Pull requests from `dev` to `main` are merged with **"Create a merge commit"**. Squash and rebase merges are disabled, so every commit on `dev` reaches `main` unchanged.

## Commits

- **One task, one commit.** A commit does one thing and leaves the build green.
- **[Conventional Commits](https://www.conventionalcommits.org/)** for every commit: `type(scope): summary`, for example `feat(index): add full-text search` or `fix(codex): read rollout files with a BOM`.
  - Types: `feat`, `fix`, `perf`, `refactor`, `docs`, `test`, `build`, `ci`, `chore`, `revert`.
  - Scopes are optional; use the area you changed (`adapters`, `claude`, `codex`, `engine`, `index`, `api`, `cli`, `web`, `site`, `docker`).
  - A breaking change adds `!` after the type or a `BREAKING CHANGE:` footer.
- CI checks every commit message in a pull request. Versions and the changelog are generated from these messages, so they matter.
- Pull request titles are plain text naming the phase (for example "Tier 1 · Phase 2: Foundations"), not Conventional Commits, because the merge commit must not be counted as a change of its own.

## Definition of done

A change is ready when:

- [ ] It meets its requirement (the ID, such as `FR-SES-04`, is in the commit body or the pull request).
- [ ] Tests cover it, and lint, type checks and tests pass (`make check`).
- [ ] The docs in `docs/` are updated if behaviour changed.
- [ ] Fixtures contain no real user data: anonymise them with `tether dev scrub`.
- [ ] It never reads credential files and never writes to an agent's folder outside the safe-write engine.

## Documentation

The design records (requirements, designs, decisions, the engineering handbook) are Markdown in `docs/`. Write plain Markdown that reads well on GitHub: tables, `<details>`, alerts (`> [!NOTE]`) and Mermaid diagrams are fine; raw CSS is not. The website is a separate React project in `site/`, written by hand: every page is a React component, so a page's text is changed in its file under `site/app/routes/`. It is published at each merge into `main` that touches `site/`, apart from releases of the app. Website commits use `docs(site):`, `build(site):`, `test(site):` or `ci:`.

## Releases

Releases are automated with [release-please](https://github.com/googleapis/release-please). It keeps a release pull request open on `main`; merging it tags the version, writes the changelog and publishes the package and the Docker image.

## Questions and reports

Bug reports and feature ideas are welcome in [GitHub Issues](https://github.com/tether-org-ai/tether-ai/issues). The project's own work is planned in the repository's docs and tracked through tags and releases. For security problems, never open a public issue: follow [SECURITY.md](SECURITY.md).
