# SRS — Tether.ai (Cross-Agent Session, Skills & MCP Manager)

<img src="design/brand/logo/svg/tether-mark.svg" alt="Tether.ai logo" width="96">

Dec 8, 2026 · @mirage_14_48 · revised Dec 17, 2026 (v0.1 ships with Claude only, section 12; GitHub Copilot app, section 3)

## 1. Introduction

**Tether.ai** is a local, open-source web app. It lets a developer see and manage every coding agent's sessions, skills and MCP servers from one screen, and move them between agents. This SRS is the project contract: what is listed here gets built, and changes go through the change control in section 14.

### 1.1 Purpose

This document defines what Tether.ai must do, how well it must do it, and how each release is accepted. It is written for the maintainers, outside contributors, and early users who test releases.

### 1.2 Scope

In scope:

- Find, read and search sessions from all supported agents and all local accounts.
- Edit, prune, fork and delete sessions, with an automatic snapshot before every write.
- Transfer a session from one agent to another, either as a full transcript or as a short handoff.
- List, view, copy, sync and delete skills across agents.
- List, view, edit, copy, sync and delete MCP server configs across agents.
- Map Claude accounts (CLI profiles and Desktop account folders) to their sessions, and move sessions between accounts.
- Share a session with another person as a single package file, and import a package someone sent, into any supported agent.
- Protect the whole app with one admin account (username and password), on localhost, in Docker and on a home server.

Out of scope for v1.0:

- A hosted, multi-user service. Tether.ai runs on the user's own machine or server.
- More than one user, roles or permissions, and sign-in through an outside identity provider (OAuth, OIDC, LDAP). There is exactly one admin.
- Sending or hosting shared packages. Tether.ai writes a file; the user sends it by any means they like (chat, email, a shared drive).
- Running agents or chatting with models inside Tether.ai. The one exception is the optional handoff summary (FR-SES-12).
- Claude.ai web chats and other cloud-only histories that have no local files.
- An MCP or skills marketplace.

### 1.3 Definitions

| Term         | Meaning                                                                                                                                                                             |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Agent        | A coding assistant that stores state on disk. Tether.ai shows nine: **Claude** (Claude Code CLI and Claude Desktop), **Codex** (Codex CLI and the ChatGPT desktop app), **OpenCode** (CLI and desktop), **Cursor** (desktop), **Cursor CLI** (the `agent` command), **Antigravity** (desktop) **Antigravity CLI** (`agy`), **Copilot CLI** (the `copilot` command, the GitHub Copilot app and the VS Code Copilot agent host) and **Copilot** (Copilot Chat in VS Code). |
| Surface      | The app a session was run in, inside one agent: for example Claude Desktop, the Claude Code CLI or VS Code. Shown as a label on each session (FR-SES-18). |
| Session      | One conversation in one agent, with its messages, tool calls and metadata.                                                                                                          |
| Transcript   | The native file or database rows that hold a session's messages.                                                                                                                    |
| Pointer file | A small metadata file that makes a session show up in an app's sidebar, such as Claude Desktop's `local_<id>.json`.                                                                 |
| Skill        | A folder with a `SKILL.md` file, following the Agent Skills format.                                                                                                                 |
| MCP server   | An entry in an agent's config that starts or connects to a Model Context Protocol server.                                                                                           |
| Adapter      | A plug-in module that reads and writes one agent's native formats.                                                                                                                  |
| UIR          | Universal Intermediate Representation: Tether.ai's own neutral session format.                                                                                                      |
| Snapshot     | A copy of every file or row a write will touch, taken before the write.                                                                                                             |
| Handoff      | A compressed summary of a session, used to seed a new session in another agent.                                                                                                     |
| Profile      | One agent identity on the machine, such as a `CLAUDE_CONFIG_DIR` or a Desktop account UUID folder.                                                                                  |
| Admin        | The one person who can sign in to a Tether.ai instance. Created on first run; there are no other users.                                                                              |
| Package      | A single `.tether` file that holds one session in UIR form, a manifest (who shared it, source agent, repository and commit) and any images. Used to share a session between people. |

### 1.4 Conventions

- Each requirement has an ID (for example FR-SES-04), a priority and a target release.
- Priority uses MoSCoW: **Must**, **Should**, **Could**, **Won't (this version)**.
- Releases are R1 to R4, defined in section 12.
- "Shall" marks a binding requirement; "may" marks an option.

## 2. Overall description

Tether.ai is a single local program with a browser front end. It reads and writes agents' files directly on the user's disk, and it does not depend on any agent's own app or account.

### 2.1 Product perspective

Tools for parts of this job already exist, each as a separate project: MCP config syncers, skills installers, and session-migration command-line tools. Tether.ai puts sessions, skills and MCP servers in one GUI. Its core is its own transfer engine, which follows the design of session-migrate (native format to a neutral format to native format) but does not call it or depend on it. See C-3.

### 2.2 Users

| User                  | Need                                                                                | Typical use                                                                        |
| --------------------- | ----------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Multi-agent developer | Keep working when one agent's quota runs out or another model suits the task better | Send a session from Claude Code to Codex and resume it there                       |
| Multi-account user    | Use several Claude subscriptions on one machine                                     | See which email owns which sessions; move sessions to the active account           |
| Power user            | Keep context clean and cheap                                                        | Remove a huge stack trace from a session and resume a clean fork                   |
| Tool tinkerer         | Same MCP servers and skills everywhere                                              | Copy 5 MCP servers from Claude Code to Cursor and OpenCode in one action           |
| Homelab or team admin | One place to look across machines                                                   | Run Tether.ai in Docker on a dev server, with agent folders mounted                |
| Teammate or friend    | Pass a session to someone working on the same repository                            | Share a session as a file in chat; they import it and resume it in their own agent |

### 2.3 Operating environment

- **OS:** Linux and macOS are Must for R1. Windows is Should for R4.
- **Runtime:** Python 3.11 or later. Started with `uvx tether-hub` or `pipx run tether-hub`. No Node.js is needed at run time.
- **Browser:** current Chrome, Firefox, Safari and Edge.
- **Docker:** an optional image, run with Docker Compose and the agent folders bind-mounted (section 11).

### 2.4 Design constraints

- **C-1 Local first.** No user data leaves the machine unless the user starts an action that needs it, such as a model call for a handoff summary.
- **C-2 Never corrupt agent data.** Every write goes through the protocol in section 8. Reading never changes a file.
- **C-3 Own transfer engine.** Tether.ai shall not import, call or bundle session-migrate. It may study it and reuse ideas. Because session-migrate is MIT licensed, any copied code must keep its copyright notice in a `THIRD_PARTY_NOTICES` file.
- **C-4 Undocumented formats.** Agent file formats are internal and change between versions. Each adapter declares the agent versions it was tested on.
- **C-5 Open source.** The license is MIT (to be confirmed in section 14), with a public repo and a contribution guide.

### 2.5 Assumptions and dependencies

- A-1: The user has normal read and write access to the agent folders in their home directory.
- A-2: Agents are closed, or idle, during a write. Tether.ai checks this (FR-SAFE-03) but cannot fully guarantee it.
- A-3: A resumed session works in the target agent if its files are in the right place and format. No agent offers an official import API, except where noted in section 3.

## 3. Supported agents and data sources

**One agent per session store.** When an agent's CLI and desktop app keep their sessions in the same place, Tether.ai shows them as **one agent**, and each session gets a surface label (Desktop, CLI). When they keep sessions in separate places, they are **two agents**, even if they share their login or configuration. This gives nine agents: Claude, Codex and OpenCode (one agent each, CLI and desktop together), Cursor and Cursor CLI, Antigravity and Antigravity CLI, and Copilot CLI and Copilot (separate). Copilot CLI is one agent for three surfaces: the `copilot` command, the GitHub Copilot app (desktop) and the VS Code agent host write their sessions into the same `~/.copilot` store, so each session carries a CLI, Desktop or VS Code label. **MCP servers and skills are shown per configuration file**: when two agents read the same file (Antigravity and Antigravity CLI share `~/.gemini/config`; Cursor and Cursor CLI share `~/.cursor/mcp.json`), a change made for one appears under both. Writes start with Claude and Codex in R2; the other agents get writes once their formats are verified (R3).

| Agent          | Sessions                                                                                                                                                                       | Skills                                                                                              | MCP config                                                                                                      | Release |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | ------- |
| Claude Code    | `~/.claude/projects/<encoded-cwd>/<uuid>.jsonl` ([cct](https://pkg.go.dev/github.com/ahmojo/codex-claude-transfer@v0.7.1))                                                     | `~/.claude/skills/`, project `.claude/skills/` ([skills CLI](https://github.com/xxchan/add-skill))  | `~/.claude.json` key `mcpServers`; project `.mcp.json` ([mcp-sync](https://github.com/ejfn/mcp-sync))           | R1      |
| Claude Desktop | Pointer files `~/.config/Claude/claude-code-sessions/<account>/<org>/local_<id>.json`, transcripts in Claude Code's folder (seen on the maintainer's machine; field names TBV) | Shared with Claude Code (TBV)                                                                       | `claude_desktop_config.json` key `mcpServers` (path TBV)                                                        | R1      |
| Codex (CLI and ChatGPT desktop) | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`, with SQLite indexes (`state_5.sqlite`); both surfaces share `~/.codex` ([report](formats/codex.md)) | `~/.codex/skills/`, project `.agents/skills/` ([skills CLI](https://github.com/vercel-labs/skills)) | `~/.codex/config.toml` tables `[mcp_servers.<name>]`, stdio only ([mcp-sync](https://github.com/ejfn/mcp-sync)) | R1 |
| Cursor (desktop and `agent` CLI) | Desktop: `~/.config/Cursor/User/globalStorage/state.vscdb` (SQLite), since 3.35.11 `~/.grok/agent-host-daemon/sessions/<id>/session.sqlite`. CLI (Grok Build): `~/.grok/agent-host/sessions/<id>/session.sqlite`. Separate stores ([report](formats/cursor.md)) | `~/.cursor/skills/` ([skills CLI](https://github.com/matrixy/skills)) | `~/.cursor/mcp.json` key `mcpServers` | R3 |
| OpenCode | `~/.local/share/opencode/opencode.db` (SQLite), shared by CLI and desktop ([report](formats/opencode.md)) | Reads `.claude/skills` by default (TBV) | `opencode.json` key `mcp` (shape TBV); `opencode mcp add` | R3 |
| Antigravity and Antigravity CLI | `~/.gemini/antigravity/conversations/<id>.db` (SQLite) and `brain/<id>/.system_generated/logs/transcript.jsonl`; CLI `agy` uses `~/.gemini/antigravity-cli/` ([report](formats/antigravity.md)) | `~/.gemini/config/skills/<name>/SKILL.md`, project `.agents/skills/` | `~/.gemini/config/mcp_config.json` key `mcpServers` | R3 |
| Copilot CLI | `~/.copilot/session-state/<id>/` (`workspace.yaml` and `events.jsonl`), shared with the GitHub Copilot app and the VS Code agent host ([report](formats/copilot.md)) | `~/.copilot/skills/`, `<project>/.github/skills/` (TBV) | `~/.copilot/mcp-config.json` key `mcpServers` | Later |
| Copilot (VS Code) | `<VS Code user dir>/workspaceStorage/<hash>/chatSessions/<id>.jsonl`, a patch log; `globalStorage/emptyWindowChatSessions/` ([report](formats/copilot.md)) | VS Code settings (TBV) | `<User>/mcp.json`, `.vscode/mcp.json` (TBV) | Later (list; messages once a real chat is inspected) |

Notes:

- **Codex has a built-in Claude importer.** It can be driven over the `codex app-server` JSON-RPC API ([zen](https://pkg.go.dev/github.com/mgreau/zen/internal/migrate)). The Codex adapter should prefer this native path for Claude to Codex transfers, and fall back to writing files only when it fails.
- **Skills are mostly portable.** Agents share the `SKILL.md` format, but some features are agent-specific ([add-skills](https://github.com/webrix-ai/add-skills)). The skills module reports those differences instead of hiding them.
- **MCP shapes differ.** Codex accepts only stdio servers, so remote servers cannot be copied to it as-is (FR-MCP-06).

## 4. Functional requirements: sessions

Sessions are the core of Tether.ai. R1 is read-only: discover, search, view, export. Writes (delete, prune, fork, transfer) start in R2, after the safety layer in section 8 is in place.

| ID        | Requirement                                                                                                                                                                                                                                                                                       | Priority | Release                                       |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | --------------------------------------------- |
| FR-SES-01 | **Discover.** Scan every adapter's locations and profiles. List each session with agent, account, project path, title, created and last-active times, message count and file size, and the start of its latest message, typed or answered; tool calls and text the agent added are not messages here. A session archived in its agent (Claude Desktop, Codex) is left out of the list and its counts, and so is a project whose sessions are all archived; both are back once a session is unarchived there. Search still finds an archived session and marks it. A Claude Desktop session that went on in a new transcript is one session, as in Claude Desktop: the transcripts it left are files of it. | Must     | R1                                            |
| FR-SES-02 | **Filter and sort** by agent, account, project, model and date range. Each filter offers only the values that fit the other filters that are on. | Must     | R1                                            |
| FR-SES-03 | **Full-text search** across message bodies of all agents. Results show a snippet and open the session at that message. The search box suggests the values of a filter while it is typed. The index is local and updates incrementally.                                                            | Must     | R1                                            |
| FR-SES-04 | **View.** Show messages in order. Tool calls and tool output are collapsed by default. Thinking blocks are shown read-only.                                                                                                                                                                       | Must     | R1                                            |
| FR-SES-05 | **Export** a session to Markdown and to UIR JSON.                                                                                                                                                                                                                                                 | Must     | R1                                            |
| FR-SES-06 | **Resume command.** Show a copyable command that resumes the session in its agent, such as `claude --resume <id>` or `codex resume <id>`.                                                                                                                                                         | Must     | R1                                            |
| FR-SES-07 | **Live-session guard.** Mark sessions that an agent is using now, and block writes to them.                                                                                                                                                                                                       | Must     | R2                                            |
| FR-SES-08 | **Delete.** Remove the transcript, the earlier transcripts of the same Claude Desktop session, pointer files and index entries. For Codex this includes the ChatGPT desktop app's own list. The session goes to Tether.ai's trash; the CLI (`tether undo`) can restore it for 30 days.                                                                                                                                                        | Must     | R2                                            |
| FR-SES-09 | **Prune.** Select messages or tool outputs to remove. Show the estimated token count before and after. Keep each tool call paired with its result.                                                                                                                                                | Must     | R2                                            |
| FR-SES-10 | **Fork.** Save an edited or pruned copy as a new native session. The original stays unchanged. A fork of a session that Claude Desktop lists is added to the same accounts.                                                                                                                                                                                                    | Must     | R2                                            |
| FR-SES-11 | **Raw transfer.** Convert a session from a source agent to a target agent through the UIR. The result can be resumed in the target. A report lists anything dropped, such as signed thinking blocks or unsupported tool types. A session that ran in a Claude Code worktree (`<project>/.claude/worktrees/<name>`) goes to the project folder unless another folder is chosen: paths in it are rewritten, and the assistant adds one last message saying the working folder changed. Sending the same session to the same agent again updates the session made the first time instead of making a second one (the target must have been quiet for 20 seconds; if it was continued since, the preview says what is replaced). A session sent or added to an agent is new there: it is listed first and its Updated time is the time it was sent (or sent again), whenever the original was last used; its messages keep the times they were written at. A session sent to Claude can go to Claude Code or to any Claude Desktop account: for a Desktop account the transcript is written to the Claude Code store and a pointer is added to that account's folder, so only that account lists it; Undo removes both. A session sent to Codex gets its row in Codex's own index (`threads` in `state_5.sqlite`), because the terminal and the desktop app list from it and not from the rollout folder; a session in which nobody typed anything is listed there by its title. Only what the person typed is a user message in the target: the notes Claude Code adds to a user turn (system reminders, task notices, local command output, the editor's open file) are left out and counted in the preview, a pasted block keeps its text without its wrapper, and a slash command stays the command that was typed. Text the agent injected as its own (a skill's instructions, a message from another session, a summary of what was compacted) goes to the target as hidden assistant context where it can hide it: the model reads it and the person's messages stay theirs. | Must     | R2 for Claude Code and Codex; R3 for the rest |
| FR-SES-12 | **Handoff transfer.** Build a short summary: goal, decisions, files touched, open problem, next step. Then either start a new session in the target agent or write `HANDOFF.md` in the project. Default extraction uses rules only; an optional model call uses a provider and key the user sets. | Should   | R3                                            |
| FR-SES-13 | **Path remap.** On transfer, or when a session is forked, rewrite the working directory so it can resume in a different project path. The person types the folder, and it has to exist.                                                                                                                                                                                 | Should   | R3                                            |
| FR-SES-14 | **Edit text.** Change the text of a user message. Changing an assistant message is allowed, with a warning.                                                                                                                                                                                       | Should   | R2                                            |
| FR-SES-15 | **Rename** a session's title where the agent stores one.                                                                                                                                                                                                                                          | Should   | R2                                            |
| FR-SES-16 | **Bulk actions.** Delete, export or transfer several sessions at once.                                                                                                                                                                                                                            | Could    | R3                                            |
| FR-SES-17 | **Usage stats.** Tokens and models per session and per agent, read from the transcripts.                                                                                                                                                                                                          | Could    | R4                                            |
| FR-SES-18 | **Surface label.** Show where each session was started (Claude: Desktop, CLI or VS Code; Codex: CLI or desktop app; Copilot CLI: CLI, Desktop or VS Code; others where the agent records it), and, when the session was continued elsewhere, every surface it was used in (for example "Started in Desktop, continued in CLI"). For Claude, also show which Desktop accounts list it in their sidebar. Sessions can be filtered by surface. | Must     | R1      |

### 4.1 Sharing sessions between people

A user can hand a session to another person, who adds it to their own agent and carries on from where it stopped. The typical case is two people who trust each other and work on the same git repository. Tether.ai only writes and reads a package file; moving the file between people is up to the users.

| ID        | Requirement                                                                                                                                                                                                                                                                                                                                                       | Priority | Release |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ------- |
| FR-SHR-01 | **Share.** Export one session as a `.tether` package: the session in UIR form with its native records, a manifest and any images. The manifest records the sharer's name (from settings, defaulting to `git config user.name`), the time, the source agent and version, and the working directory.                                                                | Must     | R2      |
| FR-SHR-02 | **Repository info.** When the working directory is a git repository, the manifest records the remote URL, branch, commit and whether there were uncommitted changes.                                                                                                                                                                                              | Must     | R2      |
| FR-SHR-03 | **Open a package.** Opening a package (Import button, drag and drop, or the CLI) shows who shared it, when, from which agent, and the repository state, and lets the user read the whole session in the viewer before adding it anywhere. Opening changes nothing on disk except Tether.ai's own data folder.                                                     | Must     | R2      |
| FR-SHR-04 | **Add to an agent.** Write the imported session as a new native session in an agent and profile the user picks. Every account is offered, each Claude Desktop account too, which then lists the session in its sidebar. The same agent as the source is near-lossless. Another agent goes through the raw transfer of FR-SES-11, with the same report of dropped items, and follows that requirement's release schedule. A package whose messages no longer link up is refused with the reason, instead of being added with messages missing.                                                  | Must     | R2      |
| FR-SHR-05 | **Choose the folder.** The user types the path of the folder the session belongs to; Tether.ai suggests none, and refuses one that is not on this computer. Paths in the session are rewritten from the sharer's folder to that one. In a container only a folder in the home folder can be used. The command line still lists local clones of the package's repository. | Must     | R2      |
| FR-SHR-06 | **Shared-by label.** Imported sessions show "Shared by <name>, <date>" in the list and viewer, and the session list can filter on "Shared with me".                                                                                                                                                                                                               | Should   | R2      |
| FR-SHR-07 | **Hide text.** The sharer can type any number of texts that must not be in the package (a password, a customer's name). Tether.ai says how often it found each one, in the conversation and in the data behind it, and writes the package after the sharer confirms. Every occurrence is then replaced with a placeholder; a package that still has one is not made. Tether.ai does not guess what is a secret, and says so. The ids that link the messages and the tool calls of a session are not replaced, so a shared session keeps all of its messages; how often a text is one of them is shown too. | Should   | R2      |
| FR-SHR-08 | **Share a handoff.** Share the short handoff brief of FR-SES-12 instead of the full session.                                                                                                                                                                                                                                                                      | Could    | Later |

## 5. Functional requirements: skills

The skills module shows which skill is installed in which agent and keeps them in step. A skill is copied as a folder; it is never converted.

| ID        | Requirement                                                                                                                                               | Priority | Release |
| --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ------- |
| FR-SKL-01 | **Inventory.** List skills per agent, at global and project scope, those the agent has built in, and those of the plugins that are on, installed or synced for a claude.ai account. A plugin's or built-in skill is view-only. Show name and description (from the `SKILL.md` front matter), path and size. | Must | R1 |
| FR-SKL-02 | **Matrix view.** A grid of skills by agents showing where each skill is installed. Flag copies of the same skill whose contents differ (by content hash). | Must     | R1      |
| FR-SKL-03 | **View.** Render `SKILL.md` and show the skill's file tree.                                                                                               | Must     | R1      |
| FR-SKL-04 | **Copy** a skill to one or more agents, at global or project scope. The user picks a real copy or a symlink.                                              | Must     | R2      |
| FR-SKL-05 | **Compatibility check.** Before copying, warn about front-matter fields or features the target agent does not support.                                    | Should   | R2      |
| FR-SKL-06 | **Delete** a skill from one agent or from all of them, through the safety layer.                                                                          | Must     | R2      |
| FR-SKL-07 | **Sync groups.** Keep a chosen set of skills the same across chosen agents. Show drift and offer a one-click fix.                                         | Should   | R3      |
| FR-SKL-08 | **Edit or create** a skill in a built-in editor that validates the front matter.                                                                          | Could    | Later |
| FR-SKL-09 | **Import from git.** Install a skill from a repository URL.                                                                                               | Could    | R4      |

## 6. Functional requirements: MCP servers

The MCP module reads each agent's MCP section into one neutral shape and writes it back in that agent's own format. It changes only the MCP section and leaves every other setting, key and comment as it was.

| ID        | Requirement                                                                                                                                                          | Priority | Release |
| --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ------- |
| FR-MCP-01 | **Inventory.** List MCP servers per agent and scope (user, project), and those of the plugins that are on, installed or synced for a claude.ai account. A plugin's server is view-only and can be copied. Show name, transport (stdio, HTTP, SSE), command or URL, arguments, env keys and enabled state. | Must     | R1      |
| FR-MCP-02 | **Matrix view.** A grid of servers by agents. Flag servers with the same name but different settings.                                                                | Must     | R1      |
| FR-MCP-03 | **Secret masking.** Env values and headers that look like secrets are masked in the UI and in logs. They are shown only after an explicit click.                     | Must     | R1      |
| FR-MCP-04 | **Edit** a server with a form or as raw JSON. Validate it before saving.                                                                                             | Must     | R2      |
| FR-MCP-05 | **Copy** one or more servers to other agents. The neutral shape is converted to each target's format, for example JSON `mcpServers` or TOML `[mcp_servers.<name>]`.  | Must     | R2      |
| FR-MCP-06 | **Transport check.** Block or warn when the target cannot run the server type, for example a remote server going to Codex, which accepts stdio only.                 | Must     | R2      |
| FR-MCP-07 | **Surgical write.** Write only the MCP section. Keep other keys, ordering and TOML comments unchanged. Show a diff before writing.                                   | Must     | R2      |
| FR-MCP-08 | **Delete or disable** a server in one agent or in all of them.                                                                                                       | Must     | R2      |
| FR-MCP-09 | **Sync groups.** Same behaviour as FR-SKL-07, for MCP servers.                                                                                                       | Should   | R3      |
| FR-MCP-10 | **Health check.** Start a stdio server or call a remote one, list its tools, and report success or the error.                                                        | Could    | Later |
| FR-MCP-11 | **Secret references.** Store `${ENV_VAR}` references instead of literal secrets when copying, where the target supports them.                                        | Could    | R4      |

## 7. Functional requirements: accounts and profiles

Tether.ai shows which account owns each session and can move sessions between accounts. It may read an agent's own config and login files to learn who is signed in, and keeps only the name, e-mail, ids and organization name from them. It never stores, copies, exports or shows a login token, key or cookie.

| ID        | Requirement                                                                                                                                                                                    | Priority | Release |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ------- |
| FR-ACC-01 | **Detect profiles.** Find the default `~/.claude`, any extra `CLAUDE_CONFIG_DIR` folders (auto-found as `~/.claude-*`, or added by the user), every Claude Desktop account and org folder, Claude Desktop's third-party inference mode (an account of its own, with its own data folder), and for the other agents their data folders, including extra `CODEX_HOME` folders (auto-found as `~/.codex-*`, or added by the user). | Must     | R1      |
| FR-ACC-02 | **Identify accounts.** Show the name, email and organization of each account, read from where the agent records them: Claude Code's state file (the signed-in account, and `knownAccounts` for a Claude Desktop account the CLI is not signed in to) and the Codex login. An account is titled with its own name; one that records none is called `Account1`, `Account2` and so on. Accounts cannot be renamed. | Must     | R1      |
| FR-ACC-03 | **Group by account.** Filter and group sessions by profile and account. A Claude Desktop account counts exactly the sessions it lists, without the archived ones; those no Desktop account lists are counted under "Claude Code".                                                                                                                        | Must     | R1      |
| FR-ACC-04 | **Move to account.** Move a Claude Desktop session from one account to another: its pointer file moves into the other account and org folder, so it leaves the first account's sidebar and appears in the second. The transcript is not changed. | Must     | R2      |
| FR-ACC-05 | **Shared history setup.** A guided setup that points several profiles' `projects/` folders at one shared folder with symlinks. It takes a snapshot first and can be undone.                    | Should   | R3      |
| FR-ACC-06 | **Launch commands.** Show the shell command or alias that starts each profile.                                                                                                                 | Could    | Later |
| FR-ACC-07 | **Copy to another account (share between Claude Desktop accounts).** Make a Claude Desktop session available in a second account while it stays in the first. Tether.ai copies the transcript under a new session id and writes a new pointer in the second account, so the two copies continue independently and never write the same file. If the two accounts belong to different organizations, Tether.ai warns that organization rules may not allow it, and that Claude cannot reuse the earlier thinking there (it shows a notice and the next replies may be slower and use more tokens). The same warning is shown for a move (FR-ACC-04). | Must     | R2      |

### 7.1 How each agent handles accounts

What Tether.ai can show depends on how the agent stores who is signed in. Tether.ai reads the agent's own config and login files for it (Claude Code's `~/.claude.json`, Codex's `auth.json`) and keeps only the non-secret fields; the rest of those files is read past and dropped.

| Agent | Accounts on one machine | What Tether.ai does |
| ----- | ----------------------- | ------------------- |
| Claude Code | Several: one `CLAUDE_CONFIG_DIR` folder per account (`~/.claude`, `~/.claude-work`) | One profile per folder |
| Claude Desktop | Several: one folder per account and org | One profile per account folder; can move sessions between them (FR-ACC-04) |
| Codex | One signed-in account per `CODEX_HOME` (shared by the CLI and the ChatGPT desktop app, which runs the same Codex on `~/.codex`). The login is the `auth.json` file inside it (its ID token carries the e-mail, name and account id), and there is no account list in `config.toml`. Several accounts mean several folders (for example `~/.codex` and `~/.codex-work`), switched with the `CODEX_HOME` variable or by a switcher tool. The CLI and the desktop app share the same folder | One profile per `CODEX_HOME` folder. The name and e-mail come from the login's ID token; the user may add a label |
| Cursor | Desktop: one account, kept in `cursorAuth/*` keys of `state.vscdb` (email and plan are readable). The `agent` CLI (Grok Build) has its own login in `~/.grok/auth.json` | One profile per surface |
| OpenCode | Several accounts per provider in the `credential` table (`opencode auth list/login/switch`); the secret column is never read | One profile; shows the credential labels, not the secrets |
| Antigravity and Antigravity CLI | One Google account, token in the OS keyring, shared by desktop and CLI. The CLI has an `AGY_ACCOUNT` variable that suggests several (TBV). Conversations are global to the `~/.gemini` folder, not per account | One profile for each, named by the address that signed in last (`app_storage.json` of the desktop app); sessions are not split by account |

## 8. Data safety

Every write to agent data can be undone. No write feature ships until this layer is done and tested. Tether.ai writes only inside the agent folders it manages and its own data folder, `~/.tether/`.

### 8.1 Write protocol

Every write (delete, prune, fork, transfer, skill or MCP change) runs these steps in order:

1. **Plan.** List every file or database row the action will touch, and show the user a preview or diff.
2. **Guard.** Check that the agent is not using the target. If it is, stop.
3. **Snapshot.** Copy every affected file into `~/.tether/snapshots/<time>-<action>/`, with a manifest of paths and hashes. SQLite databases are copied with SQLite's backup API.
4. **Write.** Write to a temporary file, flush it to disk, then rename it over the original. SQLite changes run in one transaction.
5. **Verify.** Re-read the result with the adapter. If it does not parse or the check fails, roll back from the snapshot automatically.
6. **Log.** Record the action, its snapshot and its result in the operation history.

### 8.2 Requirements

| ID         | Requirement                                                                                                                                                          | Priority | Release |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ------- |
| FR-SAFE-01 | **Read-only mode.** A `--read-only` flag disables every write. R1 ships read-only.                                                                                   | Must     | R1      |
| FR-SAFE-02 | **Snapshot first.** No write starts without a complete snapshot.                                                                                                     | Must     | R2      |
| FR-SAFE-03 | **Live-agent guard.** A change to one session is refused only while that session's own transcript changed in the last 10 seconds, the one sign of use that also holds in a container. A running agent, or a pid or session file that names the session, is a caution in the plan preview's "Points to consider" ("Claude Code may have this session open", "Codex is running. Restart it to see this change"), set apart from the plain points; the user decides, and the write is still snapshotted and undoable. A change that only makes new sessions waits for nothing. This holds for deleting, renaming and editing a Codex session too, though they also change Codex's database and name index: a running Codex is a caution ("Restart it to see this change"), not a block. Settings, MCP servers and skills wait for any use of the agent: a running process, a lock file, or a file changed in the last 10 seconds. The exception is a Claude Desktop account seen from a container, whose process cannot be seen and which leaves no lock file: a change to it, whole or by session, goes ahead with a caution that Claude Desktop could not be checked (close it first, since it may write its own settings over the change). | Must     | R2      |
| FR-SAFE-04 | **Atomic writes** as in step 4.                                                                                                                                      | Must     | R2      |
| FR-SAFE-05 | **Verify and roll back** as in step 5.                                                                                                                               | Must     | R2      |
| FR-SAFE-06 | **Undo.** The web app offers undo only when an action is made, for 5 seconds; its History is a read-only journal. The CLI (`tether undo`) can undo any action while its snapshot exists. In an agent's database only the rows the action changed go back, and lines the agent added to a log since are kept, so using the agent in between does not stop an undo.                                                                      | Must     | R2      |
| FR-SAFE-07 | **Dry run.** Every write in the CLI and API accepts `--dry-run` and returns the plan without changing anything.                                                      | Must     | R2      |
| FR-SAFE-08 | **Retention.** Snapshots are kept for 30 days or up to 2 GB by default. Both limits are configurable.                                                                | Should   | R2      |
| FR-SAFE-09 | **No credentials copied.** Tether.ai may read an agent's login and config files to learn who is signed in, but snapshots, the journal, logs, exports and shared packages never include auth tokens or credential files, and the index keeps only the non-secret account fields.                                                                       | Must     | R1      |
| FR-SAFE-10 | **A folder that cannot be written is found first.** A plan that writes in a read-only folder (a Docker mount without write access, or one that is not the user's) is refused when it is built, with the folder named and how to allow it, so that no write starts and fails halfway. A rollback does not report a file as left behind when it was never made. | Must     | R2      |

### 8.3 Access control (single admin)

Tether.ai reads private conversations and secrets, so the whole app sits behind **one admin account**, as in Portainer. The same sign-in protects a local run, a Docker container and a home server.

| ID          | Requirement                                                                                                                                                                                                                       | Priority | Release |
| ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ------- |
| FR-AUTH-01  | **Single admin.** Exactly one admin account (username and password) protects every screen and every API route, except the health check and the routes needed to set up and sign in. This applies on `127.0.0.1` too.             | Must     | R1      |
| FR-AUTH-02  | **First-run setup.** While no admin exists, the app shows a setup screen to create one. It asks for a username and a password, and nothing else. Once the admin exists, setup is refused for good. | Must     | R1      |
| FR-AUTH-03  | **Unattended setup.** The admin can be created at start-up from a username and a password file (for example a Docker secret). A password is never accepted as plain text in a flag or environment variable.                       | Should   | R1      |
| FR-AUTH-04  | **Sign in and out.** The admin signs in with username and password and can sign out. A sign-in ends after 12 hours without activity or 30 days in total, both configurable.                                                       | Must     | R1      |
| FR-AUTH-05  | **Brute-force protection.** Repeated failed sign-ins cause increasing waits. A wrong username and a wrong password get the same answer. Every attempt is logged without the password.                                             | Must     | R1      |
| FR-AUTH-06  | **Account settings.** The admin can change the username or password (the current password is required), list active sign-ins, and end one or all of them. A password change ends every other sign-in.                            | Should   | R1      |
| FR-AUTH-07  | **Password reset.** A CLI command run on the machine or in the container sets a new password and ends every sign-in. It is the only way to recover a forgotten password.                                                          | Must     | R1      |
| FR-AUTH-08  | **API tokens.** The admin can create named tokens for scripts, shown once and revocable.                                                                                                                                         | Could    | Later |

## 9. Architecture and interfaces

Tether.ai is one Python process with three layers: clients, a core service, and one adapter per agent. Adapters are the only code that knows agent formats, and they never write files themselves: they return a write plan that the safety layer carries out.

&#91;embedded content: Tether.ai architecture · clients, core, adapters, disk\]

The UI and the CLI call the same core, so every feature works in both. Adding an agent means adding one adapter, with no change to the core.

### 9.1 Technology stack

| Layer           | Choice                                             | Reason                                                  |
| --------------- | -------------------------------------------------- | ------------------------------------------------------- |
| Backend and CLI | Python 3.11+, FastAPI, Typer                       | Installs with `uvx` or `pipx`; SQLite is built in       |
| Front end       | React, Vite, TypeScript, built to static files     | Ships inside the Python package; no Node.js at run time |
| Search index    | SQLite FTS5 in `~/.tether/index.db`                | Fast full-text search with no extra service             |
| TOML editing    | `tomlkit`                                          | Keeps comments and key order (FR-MCP-07)                |
| Tests           | pytest with the fixture kit; Playwright for the UI | Round-trip tests per adapter (NFR-MAINT-02)             |

### 9.2 Adapter interface

Each adapter declares what it supports, for example `sessions.read`, `sessions.write`, `skills` and `mcp`. The UI hides actions an adapter does not support.

```python
class AgentAdapter(Protocol):
    id: str                          # "claude"
    tested_versions: list[str]       # NFR-COMP-01
    capabilities: set[str]

    def detect(self) -> list[Profile]: ...
    def installed_version(self) -> str | None: ...
    def is_live(self, profile: Profile) -> bool: ...         # FR-SAFE-03

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]: ...
    def read_session(self, ref: SessionRef) -> UIRSession: ...
    def plan_write_session(self, s: UIRSession, profile: Profile, cwd: Path) -> WritePlan: ...
    def plan_delete_session(self, ref: SessionRef) -> WritePlan: ...
    def resume_command(self, ref: SessionRef) -> str: ...

    def list_skills(self, profile: Profile) -> list[Skill]: ...
    def skills_dir(self, profile: Profile, scope: Scope) -> Path: ...

    def read_mcp(self, profile: Profile, scope: Scope) -> list[McpServer]: ...
    def plan_write_mcp(self, profile: Profile, scope: Scope, servers: list[McpServer]) -> WritePlan: ...
```

### 9.3 Universal Intermediate Representation (UIR)

The UIR is Tether.ai's neutral session format. It holds:

- **Session:** id, source (agent, agent version, native id, path), title, working directory, account, models, created and updated times.
- **Messages:** id, parent id, role (user, assistant, system, tool), time, and a list of content blocks.
- **Content blocks:** `text`, `tool_call` (name, input, call id), `tool_result` (call id, output, error flag), `thinking` (text, signed or not), `image` (file reference).
- **Usage:** token counts per message where the agent records them.
- **Passthrough:** native fields the adapter does not understand, kept as-is so same-agent edits lose nothing (NFR-REL-01).
- **Dropped:** a list of what could not be carried into a target agent, used for the transfer report.

The UIR has a version number and a published JSON Schema, so other tools can read Tether.ai exports.

### 9.4 Transfer engine

1. The source adapter reads the session into the UIR.
2. The engine normalises it: it maps tool names and arguments between the two agents using a mapping table per agent pair, and marks provider-only blocks such as signed thinking as dropped.
3. If asked, it rewrites the working directory (FR-SES-13).
4. The target adapter returns a write plan for a new native session. Where the target has an official import path, such as Codex's Claude importer, the adapter uses it.
5. The safety layer runs the plan (section 8), then the target adapter re-reads the result to check it.
6. The engine returns a report: new session id, resume command, and the dropped items.

### 9.5 Local API

| Method           | Path                                                   | Purpose                                                                   |
| ---------------- | ------------------------------------------------------ | ------------------------------------------------------------------------- |
| GET, POST        | `/api/auth/status`, `/api/auth/setup`                  | Whether setup or sign-in is needed; create the admin                      |
| POST             | `/api/auth/login`, `/api/auth/logout`                  | Sign in and out                                                           |
| GET              | `/api/sessions`                                        | List and filter sessions; `q` runs full-text search                       |
| GET              | `/api/sessions/{id}`                                   | One session in UIR form                                                   |
| POST             | `/api/sessions/{id}/export`                            | Export as Markdown or UIR JSON                                            |
| POST             | `/api/sessions/{id}/fork`                              | Fork, with messages to remove                                             |
| POST             | `/api/sessions/{id}/transfer`                          | Transfer: target agent, mode (raw or handoff), working directory, dry run |
| POST             | `/api/sessions/{id}/share`                             | Build a `.tether` package and download it                                 |
| POST             | `/api/packages`, `/api/packages/{id}/import`           | Open a received package; add it to an agent                               |
| DELETE           | `/api/sessions/{id}`                                   | Delete to trash                                                           |
| GET, POST        | `/api/skills`, `/api/skills/copy`                      | List skills; copy to agents                                               |
| GET, POST, PATCH | `/api/mcp`, `/api/mcp/copy`, `/api/mcp/{agent}/{name}` | List, copy and edit MCP servers                                           |
| GET, POST        | `/api/history`, `/api/history/{op}/undo`               | Action history; undo                                                      |

## 10. Non-functional requirements

Tether.ai must be fast on a large history, safe on localhost and on a network behind its admin sign-in, and easy for outside contributors to extend. Target numbers assume a 2022-or-newer laptop with an SSD.

| ID           | Area          | Requirement                                                                                                                                 | Priority |
| ------------ | ------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | -------- |
| NFR-PERF-01  | Performance   | First index of 10,000 sessions (about 2 GB) finishes in under 2 minutes. Later updates take under 5 seconds.                                | Must     |
| NFR-PERF-02  | Performance   | Full-text search over 10,000 sessions returns in under 500 ms.                                                                              | Must     |
| NFR-PERF-03  | Performance   | A 50 MB transcript opens in under 3 seconds, by streaming and drawing only the visible messages.                                            | Should   |
| NFR-SEC-01   | Security      | The server listens on 127.0.0.1 only by default. Every request except the health check, setup and sign-in needs a signed-in admin (FR-AUTH-01). | Must     |
| NFR-SEC-02   | Security      | Listening on another address needs an explicit flag and shows a warning. Sign-in still applies; HTTPS is provided by a reverse proxy.        | Must     |
| NFR-SEC-03   | Security      | The API checks the request origin to block cross-site requests.                                                                             | Must     |
| NFR-SEC-04   | Security      | The admin password is stored only as an Argon2id hash and must be at least 12 characters and not a common password. Sign-in ids are stored only as hashes. | Must     |
| NFR-PRIV-01  | Privacy       | No telemetry. Logs never contain message content or secrets.                                                                                | Must     |
| NFR-REL-01   | Reliability   | Editing a session in its own agent keeps every field Tether.ai does not understand, byte for byte.                                          | Must     |
| NFR-COMP-01  | Compatibility | Each adapter lists the agent versions it was tested on, and the installed version is shown. A newer, older or unreadable version is not reported and blocks nothing; the people who run Tether.ai decide which versions to trust. | Must     |
| NFR-MAINT-01 | Extensibility | Adapters are plug-ins loaded through Python entry points. A new agent needs no change to the core or the UI.                                | Must     |
| NFR-MAINT-02 | Quality       | Core test coverage is at least 80%. Every adapter has round-trip tests built from real, anonymised session files.                           | Must     |
| NFR-USE-01   | Usability     | `uvx tether-hub` opens the browser in under 30 seconds. The only first-run step is creating the admin password on one screen; discovered data shows right after. | Must     |
| NFR-USE-02   | Usability     | Every destructive action asks for confirmation and shows exactly what will change.                                                          | Must     |
| NFR-A11Y-01  | Accessibility | Full keyboard navigation and WCAG 2.1 AA colour contrast.                                                                                   | Should   |

## 11. Distribution and deployment

The main way to install is `uv tool install tether-hub`, then `tether` to start it. `uvx tether-hub` starts it without installing, for a quick try. Docker is a second option for servers and homelabs. Both run the same Python package, with the web UI built in as static files.

### 11.1 Package and CLI

- One Python package on PyPI named `tether-hub` (the name `tether-ai` belongs to another project), with the React UI built into the wheel. It installs the command `tether`, plus `tether-hub` as an alias so that `uvx tether-hub` works. The Python import package is `tether`.
- `tether` with no arguments starts the server and opens the browser.
- `tether init` is the onboarding step. It finds agents and profiles and prints a summary with the name and e-mail of each account.
- `tether admin reset-password` resets a forgotten admin password (FR-AUTH-07).
- The CLI covers the core actions without the UI: `list`, `search`, `show`, `export`, `transfer`, `delete`, `undo`, `skills …`, `mcp …`. Every write accepts `--dry-run` and `--json`.
- Versions follow semantic versioning. CI runs the tests on Linux and macOS for every pull request.

### 11.2 Docker

- An image is published to GitHub Container Registry with a sample `docker-compose.yml`.
- Agent folders are bind-mounted from the host. The container runs as the host user's UID and GID so file ownership stays correct.
- Resume commands shown in the UI still run on the host, not in the container.
- On the first visit, the web app asks for the admin's username and password (FR-AUTH-02). The admin can also be created unattended from a username and a Docker secret (FR-AUTH-03).

```yaml
services:
  tether:
    image: ghcr.io/tether-org-ai/tether-ai:latest
    user: "${TETHER_UID:-1000}:${TETHER_GID:-1000}"
    ports: ["127.0.0.1:8765:8765"]
    environment:
      TETHER_HOME_MAP: "${HOME}=/host-home"
    volumes:
      - ${HOME}/.tether:/data
      - ${HOME}:/host-home:ro                   # the whole home, read-only: a login switch in ~/.claude.json is seen at once
      - ${HOME}/.claude:/host-home/.claude:ro
      - ${HOME}/.config/Claude:/host-home/.config/Claude:ro
```

`TETHER_HOME_MAP` maps host paths to container paths, so the folders the app shows match the host. The home folder is mounted read-only. Claude Code replaces `~/.claude.json` when it saves, so a single-file mount keeps the old file and a login switch would go unseen; a folder mount does not. The container can then see all of the home folder (`~/.ssh` too), so Tether.ai must open only the agents' own folders and files in it (`tests/test_home_access.py`). The agent folders are mounted again on top, writable since R2. The full sample is `docker/compose.yaml`.

## 12. Release plan and MVP scope

The MVP is R1: a read-only hub for nine agents, with the Docker image. Each release ships only when its acceptance criteria in section 13 pass. Dates are set by the maintainers at the start of each release.

1. **R1 — Read-only hub (MVP).** v0.1 ships with Claude Code and Claude Desktop; Codex (CLI and desktop app) followed in 0.1.2; Cursor, OpenCode and Antigravity moved to R3, and Copilot has no release yet. All read-only. Where a format can't be read reliably (Cursor desktop messages are the main risk), the session is listed with its metadata and marked "content not supported yet".
   - Sessions: FR-SES-01 to 06 and 18. Skills: FR-SKL-01 to 03. MCP: FR-MCP-01 to 03. Accounts: FR-ACC-01 to 03.
   - Safety: FR-SAFE-01 and 09. Access control: FR-AUTH-01 to 07. Package: `uvx tether-hub`, `tether init` and the Docker image with its Compose file.
   - Gate for v0.1: AC-1 to AC-5, AC-12 and AC-15 pass on Claude. AC-16 moved to R3 with the other agents.
2. **R2 — Safe writes.** Claude Code, Claude Desktop and Codex.
   - Safety layer: FR-SAFE-02 to 08.
   - Sessions: FR-SES-07 to 11, 14 and 15. Raw transfer between Claude Code and Codex, both ways.
   - Skills: FR-SKL-04 to 06. MCP: FR-MCP-04 to 08. Accounts: FR-ACC-04 and 07.
   - Sharing: FR-SHR-01 to 07. Path rewriting for FR-SHR-05 ships here, ahead of the general path remap (FR-SES-13).
   - Gate: AC-6 to AC-10, AC-13 and AC-14 pass.
3. **R3 — More agents and sync.** Adds Cursor, Cursor CLI, OpenCode, Antigravity and Antigravity CLI: reading first, then writes, each after its format spike and fault tests. An agent whose spike shows that a written session can't be continued stays read-only, and a handoff is offered for it: the Cursor desktop app's chats are read-only in v0.3. The breakdown is in the [SDD](SDD.md), section 20.3, and the tasks in the [v0.3 map](implementation-map-v0-3.md).
   - Sessions: FR-SES-01 to 11, 14 and 15 for the new agents, plus 12, 13 and 16 for all.
   - Skills: FR-SKL-07. MCP: FR-MCP-09. Accounts: FR-ACC-05.
   - Not in R3: FR-SKL-08, FR-MCP-10, FR-ACC-06, FR-SHR-08, FR-AUTH-08 and the Copilot agents.
   - Gate: AC-16 and AC-17 pass.
4. **R4 — v1.0.** Adds Windows.
   - FR-SES-17, FR-SKL-09, FR-MCP-11.
   - Full user and contributor docs, including an adapter-writing guide.
   - Gate: all acceptance criteria pass on Linux, macOS and Windows.

## 13. Acceptance criteria

A release is accepted when its criteria pass on a test machine set up from the project's fixture kit. The kit holds anonymised real sessions, skills and MCP configs for each agent, including two Claude Desktop accounts.

| ID    | Release | Test                                                                                                                                                                        | Pass condition                                                                                                                                                                                                                           |
| ----- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| AC-1  | R1      | Run `uvx tether-hub` on the fixture machine.                                                                                                                                 | Every fixture session is listed with the right agent and account. The count matches the files on disk.                                                                                                                                   |
| AC-2  | R1      | Search a phrase that exists in only one message body.                                                                                                                 | That session is the first result, in under 500 ms, and opens at the matching message.                                                                                                                                                    |
| AC-3  | R1      | Export three sessions to Markdown.                                                                                                                                          | Every user and assistant message is present, in order.                                                                                                                                                                                   |
| AC-4  | R1      | Open the skills and MCP matrix views.                                                                                                                                       | Every fixture skill and server appears in the right cells. Secret values are masked.                                                                                                                                                     |
| AC-5  | R1      | Hash all agent folders, use every screen in the UI, hash again.                                                                                                             | No hash changed.                                                                                                                                                                                                                         |
| AC-6  | R2      | Delete a session, then undo.                                                                                                                                                | The files are byte-identical to the originals and the session resumes in its agent.                                                                                                                                                      |
| AC-7  | R2      | Remove a large tool output, fork, and resume the fork in Claude Code and Codex.                                                                                             | Both resume without error. The original's hash is unchanged.                                                                                                                                                                             |
| AC-8  | R2      | Transfer three fixture sessions (short, tool-heavy, over 100k tokens) from Claude Code to Codex, and back.                                                                  | Each resumes in the target. A follow-up prompt gets an answer that uses earlier context. The report lists what was dropped.                                                                                                              |
| AC-9  | R2      | Copy three MCP servers from Claude Code to Codex, one of them remote.                                                                                                       | The `config.toml` diff touches only `mcp_servers` tables and keeps comments. The remote server is blocked with a clear message.                                                                                                          |
| AC-10 | R2      | Kill Tether.ai in the middle of a write; then try to change a session its agent is writing to. | The original is intact or restored automatically. The second write is refused.                                                                                                                                                           |
| AC-12 | R1      | Repeat AC-1 in Docker Compose.                                                                                                                                              | Same result. Files the container creates in the data folder belong to the host user.                                                                                                                                                     |
| AC-13 | R2      | Share a fixture Claude Code session from fixture home A. Import it into fixture home B, where the same repository is cloned at a different path, and add it to Claude Code. | The package opens read-only with the right sharer, agent and commit. The path of the clone in home B is typed in. The new session resumes in Claude Code from that folder and shows "Shared by". Nothing in home A changed. |
| AC-14 | R2      | Share a session that contains a planted API key, typing that key as text to hide.                                                                                           | How often the key was found is shown before export, and it does not appear anywhere in the package file.                                                                                                                                 |
| AC-15 | R1      | Start on an empty data folder. Create the admin with a username and a password, then try setup again. Call the API without signing in. Sign in with a wrong password 6 times. Then run `tether admin reset-password`. | The admin is created and the app opens; the second setup is refused. Every API route except health, setup and sign-in answers 401. The sixth failed attempt has to wait. After the reset the old password and every earlier sign-in stop working. |
| AC-16 | R3 | Repeat AC-1 to AC-4 on the fixture machine for Cursor, Cursor CLI, OpenCode, Antigravity and Antigravity CLI. (Copilot CLI and Copilot: when their adapters are built.) | Every fixture session is listed with the right agent. Sessions whose content can't be read are marked "content not supported yet" and still show title, project and date. No credential file is read. |
| AC-17 | R3 | Repeat AC-6 to AC-9 for Cursor, Cursor CLI, OpenCode, Antigravity and Antigravity CLI. | All pass for each agent whose write spike succeeded. For an agent whose spike failed, no write is offered, and a handoff starts a session that continues there. |

## 14. Risks, open questions and change control

The biggest risk is that agents change their internal formats without notice. Version warnings, fixture tests and the safety layer contain it.

### 14.1 Risks

| Risk                                                                                       | Impact                                          | Mitigation                                                                                                        |
| ------------------------------------------------------------------------------------------ | ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| An agent update changes its session format                                                 | Transfers or edits break; data could be damaged | NFR-COMP-01 tested versions and fixtures; round-trip fixture tests in CI; the safety layer in section 8 |
| Claude Desktop pointer files change or get checked against the account                     | FR-ACC-04 stops working                         | Test on every Desktop release before R2 ships; keep the feature behind a version check                            |
| Provider-specific content (signed thinking, special tool types) cannot move between agents | Transferred sessions lose detail                | Drop it and list it in the transfer report; offer handoff mode (FR-SES-12)                                        |
| MCP and skills tools already exist                                                         | Weaker reason to switch                         | Lead with sessions; MCP and skills sit on the same screen and safety layer, which no other tool offers            |
| Provider terms of service                                                                  | Users misuse account moves                      | Tether.ai moves local history only, never credentials; the README asks users to follow each provider's terms      |
| The admin forgets the password, or a weak password is used on a network                  | Locked out, or the instance is taken over       | CLI reset on the machine (FR-AUTH-07); 12-character minimum, common-password check and sign-in back-off (FR-AUTH-05, NFR-SEC-04) |
| Scope creep with few maintainers                                                           | Releases slip                                   | MoSCoW priorities and the change control below                                                                    |

### 14.2 Open questions

- [x] Project name: **Tether.ai** (decided 9 December 2026). Logo in `docs/design/brand/`.
- [x] Package name: `tether-hub` on PyPI (decided 14 December 2026; `tether-ai` is taken). The repository and the container image stay `tether-ai`.
- [x] License: MIT (decided 14 December 2026).
- [ ] Check every TBV entry in section 3 on real installs.
- [ ] Confirm the account fields stored in Claude Desktop's `local_<id>.json` files.
- [ ] Which model providers the optional handoff summary supports.

### 14.3 Change control

- This SRS is version **0.34 (draft)**, dated 31 December 2026.
- 0.34: each filter of the session list offers only the values that fit the other filters that are on (FR-SES-02). No requirement ID changes. Reason: with one agent chosen, the account filter still listed the accounts of every agent. Release impact: 0.3.0.
- 0.33: Antigravity's and Antigravity CLI's conversations can be edited, forked and received in v0.3, and their account shows its address, read from the desktop app's settings file. No requirement ID changes. Reason: the write spike passed in both programs with a signed-in account, and the maintainer allowed the file. Release impact: v0.3.
- 0.32: Gemini CLI is removed from the project, and AC-11 with it; the number AC-11 is not used again. Reason: the maintainer decided it is not needed. Antigravity and Antigravity CLI, which also keep their data under `~/.gemini`, are not affected. Release impact: v0.3.
- 0.31: Gemini CLI leaves R3 and has no release; AC-11 goes with it. Cursor's chats are read-only in v0.3, and Antigravity's conversations can be deleted and renamed but not forked, edited or received. No requirement ID changes. Reason: there were no Gemini CLI sessions to build the adapter from, and a written session was not shown to continue in Cursor or Antigravity. Release impact: v0.3.
- 0.30: R3 is broken down. Gemini CLI is scheduled for it; Cursor, OpenCode and Antigravity move from R1 to R3 for reading, which was never built, and may stay read-only if their write spike fails (AC-16, AC-17). FR-SKL-08, FR-MCP-10, FR-ACC-06, FR-SHR-08 and FR-AUTH-08 leave R3 and have no release. FR-SES-13 also covers a fork. No requirement ID changes. Reason: the maintainer set the scope of v0.3. Release impact: v0.3.
- 0.29: the search box suggests the filters and their values (agents, accounts, projects, days and who said it) while one is typed (FR-SES-03). No requirement ID changes. Reason: a filter was only useful to someone who already knew what to write after the colon. Release impact: the release after 0.2.0.
- 0.28: the first-run setup asks only for a username and a password; the one-time code printed in the terminal is gone (FR-AUTH-02, AC-15). No requirement ID changes. Reason: many people who use Tether.ai are not technical and do not know to look in a terminal. Release impact: the release after 0.2.0. Until the admin exists, someone else who can reach the port can create it; by default only this computer can.
- 0.27: the notice that the search index is damaged has a button to rebuild it. No requirement ID changes. Reason: people with a damaged index reinstalled the app, which keeps the data folder and so the damage, and the command that repairs it needs the app stopped. Release impact: the release after 0.2.0.
- 0.26: the person who shares a session types the text to hide and confirms after seeing how often it was found; Tether.ai no longer guesses which values are secrets (FR-SHR-07, AC-14). No requirement ID changes. Reason: the guesses missed real secrets, listed thousands of harmless values, and made a 5 MB session take minutes to share. Release impact: the release after 0.2.0. Nothing is hidden unless the sharer asks for it, which the share dialog and `tether share` say.
- 0.25: the person who receives a session types the path of the folder it belongs to, and Tether.ai checks that it is there; the folder browser of 0.22 is gone (FR-SHR-05, AC-13). No requirement ID changes. Reason: typing or pasting a path is simpler than browsing to it. Release impact: the release after 0.2.0.
- 0.24: a damaged index is built again by itself, and a copy of Tether.ai does not start on a data folder that a copy on another system kernel is using (Docker on a Mac next to `uvx`). No requirement ID changes. Reason: two such copies damaged the index on a user's Mac, which left Codex out of the list. Release impact: the release after 0.2.0.
- 0.23: hiding secrets no longer changes the ids that link a shared session's messages (FR-SHR-07), and a package where they are broken is neither made nor added to an agent (FR-SHR-04). A session in which nobody typed anything is listed in Codex by its title (FR-SES-11). No requirement ID changes. Reason: a shared Codex session reached the other person with only its last few messages. Release impact: the release after 0.2.0.
- 0.22: the person who receives a session browses to the folder it belongs to; the web app no longer looks for clones, compares commits or shows git commands (FR-SHR-05, AC-13). No requirement ID changes. Reason: the list of clones was hard to understand, and the choice is only which folder. Release impact: the release after 0.2.0.
- 0.21: a shared session can be added straight to a Claude Desktop account, as a sent one can (FR-SHR-04), and both screens say whether it will show in Claude Desktop. No requirement ID changes. Reason: only Claude Code was offered, so the session never showed in Claude Desktop. Release impact: v0.2.
- 0.20: changing agent files is on by default, and the sample Compose file mounts the agent folders writable (section 11.2). AC-10 refuses a write to a session that was written to in the last 10 seconds, as FR-SAFE-03 says; a running agent alone is a caution. Reason: release 0.2.0.
- 0.19: undo puts back only what the change touched in files an agent keeps writing to, and deleting a Codex session also takes it off the ChatGPT desktop app's own list (FR-SES-08, FR-SAFE-06). No requirement ID changes. Reason: a deleted session stayed in the desktop app, and a change could no longer be undone once Codex had been opened.
- 0.18: each session in the list shows the start of its latest message, not of its first one (FR-SES-01).
- 0.17: a session whose file changed in the last 20 seconds is tagged "In use" in the list and on its page, also when Tether.ai runs in a container (FR-SES-01). No requirement ID changes. Reason: the tag depended on seeing the agent's process, so it hardly ever showed.
- 0.16: the skills of Claude and Codex plugins, those claude.ai syncs for an account and those Codex has built in are listed, view-only (FR-SKL-01). The Skills and MCP servers screens are a **beta and read-only**: their buttons for FR-SKL-04 to 06 and FR-MCP-04 to 08 are shown disabled, while the API and the command line keep them. No requirement ID changes. Reason: the next releases are about sessions only.
- 0.15: the MCP servers of Claude and Codex plugins are listed, view-only, with a column for each group of plugins; they can be copied (FR-MCP-01).
- 0.14: each Claude Desktop account shows the same sessions in Tether.ai as in Claude Desktop. The earlier transcripts of a Desktop session are part of it, not sessions (FR-SES-01, FR-SES-08); a fork of a Desktop session is added to its accounts (FR-SES-10); Claude Desktop's third-party inference mode is an account (FR-ACC-01); and the counts of an account are those of its own list (FR-ACC-03). No requirement ID changes. Reason: the two lists had different sessions and different counts.
- 0.13: sessions archived in their agent, and projects with no active session, are no longer in the sessions list, its filters or the sidebar counts (FR-SES-01). Search still finds them; the API and `tether list` give them on request. No requirement ID changes. Reason: the person archived them to get them out of the way.
- 0.12: from a container, a change to the whole of a Claude Desktop account (settings, MCP servers, skills) no longer stops with "Claude is in use"; it goes ahead with a caution that Claude Desktop could not be checked (FR-SAFE-03, ADR-16). No requirement ID changes. Reason: a running agent is a caution, not a block, and the block could not be lifted from a container.
- 0.11: a session sent to Claude (FR-SES-11) can go to a Claude Desktop account as well as to Claude Code: a pointer in that account's folder lists it. No requirement ID changes. Reason: the person uses Desktop accounts as much as the CLI.
- 0.10: accounts are no longer labelled by the user (FR-ACC-02). Each profile is titled with its account's own name, read from the agents' files; an account that records no name is called `Account1`, `Account2` and so on, with its e-mail and organization shown under the title. Agents' own config and login files may be read to learn who is signed in, but only the name, e-mail, ids and organization name are kept (FR-SAFE-09). Reason: one name per account, the same everywhere, and nothing to maintain by hand.
- 0.9: a session sent or added to an agent is listed first, with the time it was sent as its Updated time (FR-SES-11). No requirement ID changes. Reason: it is new in the target, and it sat far down the list under the time of the original's last message. Release impact: v0.2.
- 0.8: the plan preview shows what it has to say as one calm list, "Points to consider", instead of one warning per line; only a live-agent note or a blocked change is set apart as a caution (FR-SAFE-03). No requirement ID changes. Reason: most notes are plain information, and a column of yellow warnings made every change look dangerous. Release impact: v0.2.
- 0.7: Tether.ai no longer warns about a newer or unreadable agent version, in the app, the plan preview or the CLI (NFR-COMP-01). The installed version is still shown. Reason: the maintainers follow agent versions themselves, day to day, and a warning on every update was noise. Release impact: v0.2.
- 0.6: a newer or unreadable agent version no longer switches that agent to read-only; Tether.ai warns and the user decides (NFR-COMP-01). Reason: agents update far more often than Tether.ai releases, so writes would usually be off. Release impact: v0.2.
- 0.5: the GitHub Copilot app (desktop) is a third surface of the `copilot-cli` agent, because it keeps its sessions in the CLI's store (section 3 and FR-SES-18). The number of agents and the requirement IDs are unchanged. Release impact: none for v0.1; it ships with the Copilot CLI adapter in 0.1.x.
- 0.4: R1 ships first with Claude only (v0.1: Claude Code and Claude Desktop). The other R1 agents follow in 0.1.x releases; their requirements are unchanged, and AC-16 moves to 0.1.x with them (sections 12 and 13). Reason: ship a tested release now instead of waiting for every agent's fixtures.
- 0.3 (also, 16 December): the Docker sample in 11.2 runs as `TETHER_UID`/`TETHER_GID`, keeps the data folder at `/data` and mounts the agent folders read-only (section 11.2; no requirement ID changes).
- 0.3 (also, 14 December): the PyPI package is `tether-hub`; license MIT.
- 0.3 (also, 15 December): added GitHub Copilot CLI and Copilot Chat in VS Code as two more read-only R1 agents (`copilot-cli`, `copilot`); R1 now covers nine agents. Copilot CLI sessions started from VS Code carry a VS Code label. The VS Code chat format is only partly known: its adapter lists sessions in v0.1 and reads messages once a real chat has been inspected (see formats/copilot.md).
- 0.3 (also, 14 December): agents are grouped by session store: Claude, Codex and OpenCode are one agent each (CLI and desktop together, told apart by a surface label); Cursor and Cursor CLI, and Antigravity and Antigravity CLI, are separate agents that share some configuration files. MCP servers and skills are shown per configuration file.
- 0.3 (also, 14 December): added FR-ACC-07 (copy a Claude Desktop session to another account) and FR-SES-18 (surface label: Desktop, CLI or VS Code); FR-ACC-04 reworded as a real move.
- 0.3 (also, 10 to 13 December): R1 now covers six agents, read-only (Cursor, OpenCode and Antigravity moved forward from R3 and R4; Gemini CLI is no longer scheduled) and includes the Docker image; AC-12 moved to R1; added AC-16 and AC-17 and the account table in section 7.1.
- 0.3: added single-admin access control (section 8.3, FR-AUTH-01 to 08, NFR-SEC-04, AC-15); NFR-SEC-01 and 02 no longer use a start-up token or a separate network password; NFR-USE-01 now allows the one-screen admin setup.
- 0.2: added session sharing between people (section 4.1, FR-SHR-01 to 08, AC-13, AC-14). Renamed the product from Switchboard (working name) to Tether.ai and added the official logo.
- To change a requirement, commit the change to this document on `dev` with a `docs(srs):` message, bump its version and change log, and update the affected tasks in the implementation map. Name the requirement IDs affected, the reason and the release impact in the commit message.
- A maintainer approves or rejects it. Approved changes update this document and raise its version number.
- Requirement IDs are never reused. A removed requirement keeps its ID, marked **Withdrawn**.

### Sources

Checked on 8 December 2026: [session-migrate](https://github.com/xhluca/session-migrate) · [codex-claude-transfer (cct)](https://pkg.go.dev/github.com/ahmojo/codex-claude-transfer@v0.7.1) · [zen migrate package](https://pkg.go.dev/github.com/mgreau/zen/internal/migrate) · [agent-migrator](https://pypi.org/project/agent-migrator/0.1.0/) · [mcp-sync](https://github.com/ejfn/mcp-sync) · [Vercel skills CLI](https://github.com/vercel-labs/skills) · [add-skill](https://github.com/xxchan/add-skill) · [add-skills](https://github.com/webrix-ai/add-skills)
