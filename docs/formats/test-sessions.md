# Test sessions to create

The first inspection ran on very little data, so parts of the reports are marked **TBV** (to be verified). This checklist creates the missing sessions. Do it once, in a throwaway folder, then tell Claude "sessions are ready" and it re-inspects (read-only) and closes the TBV items.

> [!IMPORTANT]
> Use only the sandbox folder and the harmless prompts below. Don't paste real code, keys or private text into these sessions: the files they create will later be copied (scrubbed) into the test fixtures.

## 0. Set up the sandbox (once)

```bash
mkdir -p ~/tether-sandbox && cd ~/tether-sandbox
git init -q
printf 'def hello():\n    return "hello"\n\nprint(hello())\n' > hello.py
git add . && git -c user.name=t -c user.email=t@example.com commit -qm "init"
```

Use `~/tether-sandbox` as the project folder in every app below.

## The three prompts

| Name | Prompt to type | What it produces |
|---|---|---|
| **A, chat** | `Read hello.py and explain what it does in one sentence.` | A short session with a file read |
| **B, edit and run** | `Add a function goodbye() to hello.py that returns "bye", call it, then run python3 hello.py and show the output.` | A file edit and a shell command, the tool-call records we are missing |
| **C, resume** | Resume session B and send: `Now add a short docstring to goodbye().` | A resumed session (shows how continuing a session is recorded) |

Approve the edit and the command when the agent asks.

## Per agent

Tick each box as you go.

### Codex (the biggest gap: 1 session so far)
- [ ] **ChatGPT desktop app**, project `~/tether-sandbox`: run **A**, then **B**, then **C**. Use the Codex mode of the app, not a plain chat.
- [ ] **Codex CLI** (`cd ~/tether-sandbox && codex`): run **B**.
- [ ] In the ChatGPT desktop app, **archive** one of the sessions.
- [ ] Note: does the CLI's `codex resume` list the sessions you made in the desktop app, and does the desktop app list the CLI's? (yes or no, each way)

### Cursor
- [ ] **Cursor desktop**, open the folder `~/tether-sandbox`: run **A**, then **B** in Agent mode.
- [ ] **Cursor CLI** (`agent` in `~/tether-sandbox`): run **B**, and let the turn finish (the last one failed).
- [ ] Send **A** once in a Cursor desktop window with **no folder open**.

### OpenCode
- [ ] **OpenCode CLI** in `~/tether-sandbox`: run **B**.
- [ ] **OpenCode desktop**, same folder: run **A**, then **C** on the CLI's session if the app lets you.
- [ ] **Fork** one session (the app's fork or "branch" action) and ask for a **sub-agent task** once, for example: `Use a subagent to count the lines in hello.py.`
- [ ] Run `opencode auth list` and write down the **labels** it shows (no secrets).
- [ ] Create `~/tether-sandbox/opencode.json` with one harmless MCP server of your choice (for example a filesystem server limited to the sandbox), then start a new session.

### Antigravity
- [ ] **Antigravity desktop**, open `~/tether-sandbox`: run **A**, then **B**, and accept a **plan or artifact** if it offers one.
- [ ] **`agy` CLI** in `~/tether-sandbox`: run **B**.
- [ ] If you have a second Google account: try `AGY_ACCOUNT` as described by `agy --help`, and note what changes.

### Gemini CLI
Google serves Gemini CLI only to people with a Gemini Code Assist Standard or Enterprise licence, or with a paid API key. Without one of these, skip this part: Gemini CLI is then left out of this version (decision D5).

- [ ] Install it (`npm install -g @google/gemini-cli`), run `gemini` in `~/tether-sandbox` and sign in.
- [ ] Run **A**, then **B**, and let both turns finish. Quit.
- [ ] Start it again with `gemini --resume latest` and send **C**.
- [ ] In a new session, run **A**, then `/rewind` to the first prompt and send **A** again.
- [ ] In a new session, run **A**, then `/chat save first`, and `/compress`.
- [ ] Ask for a **sub-agent task** once, for example: `Use a subagent to count the lines in hello.py.`
- [ ] Note: the version (`gemini --version`), and what `gemini --list-sessions` prints (the number of sessions is enough).

### GitHub Copilot (CLI and VS Code)
- [ ] **Copilot CLI** (`cd ~/tether-sandbox && copilot`): run **B**, quit, then run `copilot --resume` and send **C**. Note whether it lists the sessions VS Code started.
- [ ] **VS Code, Copilot Chat, Ask mode**, folder `~/tether-sandbox`: run **A**.
- [ ] **VS Code, Copilot Chat, Agent mode**, same folder: run **B**. Afterwards check whether a new folder appeared in `~/.copilot/session-state/` (yes or no).
- [ ] **VS Code with no folder open:** send **A** once in the chat panel.
- [ ] If the CLI offers it, **fork** one session (`/fork` or similar) and note the command.
- [ ] If you have two GitHub accounts: sign out and in with the second one in the CLI or VS Code and note what happens to the session list.

### Claude (already well covered; two small additions)
- [ ] Make a second profile: `CLAUDE_CONFIG_DIR=~/.claude-test claude`, sign in with any account (or skip if you have only one), run **A** in `~/tether-sandbox`.
- [ ] In **Claude Desktop**'s Code tab, run **B**, then use **rewind** (edit an earlier prompt) once.

## What to send back

Just the message "sessions are ready", plus:

1. The answers to the notes above (Codex list each way, OpenCode labels, Antigravity `AGY_ACCOUNT`).
2. Anything that failed or looked odd (a login prompt, an error, an app that wouldn't open the folder).

Claude then counts the new sessions per agent, inspects the new record types (tool calls, forks, sub-agents, archive, rewind), and updates the reports in this folder.

## If you'd rather Claude runs the CLI parts

The CLI steps (Codex, Cursor `agent`, OpenCode, `agy`, Claude profile) can be run by Claude from a terminal. They use your logins and your quota, and they write into your real agent folders, so Claude will do it only if you say so. The desktop steps always need you.
