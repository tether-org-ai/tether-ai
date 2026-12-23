<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/logo/svg/tether-lockup-on-dark.svg">
    <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/logo/svg/tether-lockup.svg" alt="Tether.ai" height="72">
  </picture>
</p>

<p align="center">
  <b>One place to see, search and manage your coding agents' sessions, MCP servers and skills.</b><br>
  Claude, Codex, Cursor, OpenCode, Antigravity and GitHub Copilot, side by side, on your own machine.
</p>

<p align="center">
  <a href="https://github.com/tether-org-ai/tether-ai/actions/workflows/ci.yml"><img src="https://github.com/tether-org-ai/tether-ai/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/tether-org-ai/tether-ai/releases"><img src="https://img.shields.io/github/v/release/tether-org-ai/tether-ai?include_prereleases&sort=semver&label=release" alt="Latest release"></a>
  <a href="https://github.com/tether-org-ai/tether-ai/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-555" alt="Linux and macOS">
  <img src="https://img.shields.io/badge/status-alpha-orange" alt="Alpha">
</p>

---

> [!NOTE]
> **v0.1 reads Claude (Claude Code and Claude Desktop) and, from 0.1.2, Codex (the CLI and the ChatGPT desktop app); the other agents follow in 0.1.x releases.** It is an early release: it only reads, and never changes an agent's files.

## Why

If you use more than one coding agent, your work is scattered: Claude Code sessions in one folder, Codex rollouts in another, Cursor chats inside a database, MCP servers and skills configured separately in each tool. Tether.ai puts them in one web app that runs locally (v0.1 reads Claude and Codex so far):

- **Find anything.** Full-text search across every agent's sessions, with filters for agent, project, account and date.
- **Read sessions the same way.** One viewer for every agent, with tool calls, thinking and images.
- **See every MCP server and skill** *(beta, read-only)*. A matrix shows what each agent has, plugins included, what differs and what is missing.
- **Know which account owns what.** Claude Desktop accounts, Claude Code profiles, Codex homes and OpenCode credentials, mapped to their sessions.
- **Move work between agents** *(planned for v0.2)*. Send a session from Claude Code to Codex and resume it there; copy a session to another Claude Desktop account; share a session with a teammate as a `.tether` file.

From v0.2, every change is planned, previewed, snapshotted and undoable. Nothing leaves your machine.

## Supported agents

| | Agent | Surfaces | v0.1 (read) | v0.2+ (write) |
|---|---|---|---|---|
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/Claude_Symbol_0.svg" width="20" alt=""> | **Claude** | Claude Code CLI, Claude Desktop | v0.1 | Planned |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/OpenAI_Symbol_dark.svg" width="20" alt=""> | **Codex** | Codex CLI, ChatGPT desktop app | 0.1.2 | Planned |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/OpenCode_Symbol_0.svg" width="20" alt=""> | **OpenCode** | CLI, desktop app | 0.1.x | Later |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/Cursor_Symbol_dark.svg" width="20" alt=""> | **Cursor** | Desktop app | 0.1.x | Later |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/Cursor_Symbol_dark.svg" width="20" alt=""> | **Cursor CLI** | `agent` command | 0.1.x | Later |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/Google_Antigravity_Symbol_0.svg" width="20" alt=""> | **Antigravity** | Desktop app | 0.1.x | Later |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/Google_Antigravity_Symbol_0.svg" width="20" alt=""> | **Antigravity CLI** | `agy` command | 0.1.x | Later |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/GitHub_Copilot_Symbol_dark.svg" width="20" alt=""> | **Copilot CLI** | `copilot` command, GitHub Copilot app, the VS Code Copilot agent host | 0.1.x | Later |
| <img src="https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docs/design/brand/GitHub_Copilot_Symbol_dark.svg" width="20" alt=""> | **Copilot** | Copilot Chat in VS Code | 0.1.x | Later |

How each agent stores its sessions and accounts is documented in [`docs/formats/`](https://github.com/tether-org-ai/tether-ai/blob/main/docs/formats/README.md).

## Quick start

```bash
uvx tether-hub
```

That starts Tether.ai on `http://127.0.0.1:8765`, finds your agents and opens the browser. On first run you create the admin account with the setup code printed in the terminal. To keep it installed:

```bash
uv tool install tether-hub
```

Or run it with Docker, on a dev server or a homelab:

```bash
curl -fsSL https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docker/compose.yaml -o compose.yaml
TETHER_UID=$(id -u) TETHER_GID=$(id -g) docker compose up -d
docker compose logs tether
```

The [quick start](https://github.com/tether-org-ai/tether-ai/blob/main/docs/quick-start.md) has the details.

## Privacy and safety

- **Local only.** The server listens on `127.0.0.1` and behind an admin sign-in. No telemetry, no cloud.
- **Read-only by default.** v0.1 never writes to your agents' folders.
- **Safe writes, later.** From v0.2, every change is a plan you preview, taken after a snapshot, written atomically, verified, and undoable: for 5 seconds in the app, and for 30 days with `tether undo`.
- **Credentials are never read.** Login and token files of every agent are on a deny-list.

## Documentation

| Document | What it covers |
|---|---|
| [Software requirements (SRS)](https://github.com/tether-org-ai/tether-ai/blob/main/docs/SRS.md) | What Tether.ai does, release by release, and how each release is accepted |
| [Software design (SDD)](https://github.com/tether-org-ai/tether-ai/blob/main/docs/SDD.md) | Architecture, adapters, the safe-write engine, API, CLI and UI design |
| [Agent formats](https://github.com/tether-org-ai/tether-ai/blob/main/docs/formats/README.md) | How each agent stores sessions and accounts, and how its CLI relates to its desktop app |
| [Engineering handbook](https://github.com/tether-org-ai/tether-ai/blob/main/docs/engineering-handbook.md) | How the project is built, tested, released and documented |
| [UI design](https://github.com/tether-org-ai/tether-ai/blob/main/docs/design/ui-design.html) | The screens of the web app (open the file in a browser) |
| [Logo kit](https://github.com/tether-org-ai/tether-ai/blob/main/docs/design/brand/logo/README.md) | Logo files and usage rules |

## Roadmap

| Release | Scope |
|---|---|
| **v0.1** | Read-only hub, Claude first, Codex in 0.1.2 and the other agents in later 0.1.x releases: sessions, search, viewer, export, MCP and skills matrices, accounts, admin sign-in, Docker image |
| **v0.2** | Safe writes for Claude and Codex: delete, prune, fork, transfer between agents, copy between accounts, session sharing |
| **v0.3** | Sessions first: writes for the other agents, handoff summaries. The Skills and MCP servers screens stay a read-only beta until sessions are complete |
| **v1.0** | Windows support and complete documentation |

Releases are cut automatically from [Conventional Commits](https://www.conventionalcommits.org/); the changelog (`CHANGELOG.md`) appears with the first release.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](https://github.com/tether-org-ai/tether-ai/blob/main/CONTRIBUTING.md) for the development setup, the branch model (all work lands on `dev`) and the commit rules, and follow the [code of conduct](https://github.com/tether-org-ai/tether-ai/blob/main/CODE_OF_CONDUCT.md). To report a vulnerability, see [SECURITY.md](https://github.com/tether-org-ai/tether-ai/blob/main/SECURITY.md).

## License

[MIT](https://github.com/tether-org-ai/tether-ai/blob/main/LICENSE).

Tether.ai is an independent project. It is not affiliated with or endorsed by Anthropic, OpenAI, Anysphere (Cursor), xAI, Google, GitHub or Microsoft (Copilot) or the OpenCode project. Their names and logos are trademarks of their owners and are used only to identify the agents that Tether.ai works with.
