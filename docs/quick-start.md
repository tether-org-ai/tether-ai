# Quick start

Tether.ai puts the sessions, skills and MCP servers of your AI coding agents in one place, on your own machine. It reads and changes the sessions of **Claude Code, Claude Desktop** and **Codex** (the CLI and the ChatGPT desktop app), and from version 0.3 also those of **OpenCode** (the CLI and the desktop app) and the **Cursor CLI**. It reads the chats of the **Cursor** desktop app and does not change them. It reads the conversations of **Antigravity** and its `agy` command, and can delete and rename them. Every change is shown first and can be undone. The Skills and MCP servers screens are a read-only beta. GitHub Copilot follows in a later release.

You need Linux or macOS, and [uv](https://docs.astral.sh/uv/) (or pipx). To run it with Docker instead, go to [step 5](#5-run-it-with-docker).

## 1. Install it

```bash
uv tool install tether-hub
tether
```

The first command puts `tether` on your `PATH`; `pipx install tether-hub` works too. With no arguments, `tether` starts the server on `http://127.0.0.1:8765` and opens the browser, like `tether serve`. Stop it with `Ctrl+C`.

If the terminal says that `tether` is not found, run `uv tool update-shell` and open a new terminal. Upgrade with `uv tool upgrade tether-hub`.

## 2. Just want to try it?

```bash
uvx tether-hub
```

`uvx` downloads Tether.ai into a cached environment and starts it, without adding a `tether` command to your machine. Your admin account and your history are kept in `~/.tether`, so they are still there if you install it later.

## 3. Create the admin account

Tether.ai has one account, the admin, and every page needs it. The first time it starts, the browser opens on the setup page. Choose a username and a password of at least 12 characters, and you are in.

If the browser does not open, go to `http://127.0.0.1:8765` yourself. Version 0.2.0 and before also ask for a setup code, which they print in the terminal.

## 4. What you see

- **Sessions**: every session of the agents above on this machine, newest first, with its project, account, model and where it ran (CLI, Desktop or VS Code). Filter by agent, account, project, date and model. Select several to delete, send, hand over or export them together.
- **A session**: the conversation along its active path, tool calls and thinking folded, the command that resumes it (`claude --resume …`), and Markdown or JSON export.
- **Search**: full text over every session. Use `"exact phrases"` and the filters `agent:`, `account:`, `project:`, `after:` and `role:`; the box suggests the values of each one as you type it.
- **Skills** and **MCP servers** (beta, read-only): one matrix each, with a row per skill or server and a column per folder or config file, and per group of plugins, so you can see what is the same, what differs and what is missing. Secrets are masked; you can reveal one value at a time. A **sync group** is the one thing here that changes files: it keeps the skills or servers you choose the same in several places.
- **Accounts**: each Claude Code config folder and each Claude Desktop account, with the sessions it holds. Each is shown by the name its agent records. **Share history** lets several Claude Code profiles keep their sessions in one folder.

The same is in the terminal:

```bash
tether doctor
tether list --limit 10
tether search "connection refused"
tether show 3f9a2c
tether export 3f9a2c --format md --output session.md
tether export 3f9a2c 81bd07 --output sessions.zip
tether handoff 3f9a2c --print
tether skills list
tether mcp list
tether accounts list
```

A session key can be shortened to its first 6 characters. Every listing takes `--json`.

## 5. Run it with Docker

The image is `ghcr.io/tether-org-ai/tether-ai`. The sample Compose file runs it as your user, mounts your home folder read-only and the agent folders writable, and publishes the port on `127.0.0.1` only:

```bash
curl -fsSL https://raw.githubusercontent.com/tether-org-ai/tether-ai/main/docker/compose.yaml -o compose.yaml
TETHER_UID=$(id -u) TETHER_GID=$(id -g) docker compose up -d
docker compose logs tether
```

The container can see your whole home folder (`~/.ssh` too), read-only, so that a switch to another Claude account is noticed without a restart. Tether.ai opens only the agents' own folders and files in it, never the rest; a test checks that. If you would rather not share the home folder, the comments in `compose.yaml` say what to remove and what you lose. To allow no changes, set `TETHER_READ_ONLY` in the file. Open `http://127.0.0.1:8765` to create the admin account; the last command shows the server's output. The mounts of OpenCode, Cursor CLI, Cursor's settings and Antigravity are in the file too, commented: without them Tether.ai still reads those agents and cannot change them. On macOS, edit `compose.yaml` to mount `~/Library/Application Support/Claude` instead of `~/.config/Claude` (the line is there, commented). To create the admin without the setup page, use the `TETHER_ADMIN_USERNAME` and `TETHER_ADMIN_PASSWORD_FILE` lines of the file, with the password in a Docker secret.

## 6. If something is wrong

```bash
tether doctor
```

It shows the version, where Tether.ai looks for agents, the profiles it found, the data folder and the state of the search index. The [FAQ](faq.md) answers the common questions.
