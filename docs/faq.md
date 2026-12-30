# FAQ

## Does anything leave my machine?

Not unless you ask for it. Tether.ai runs on your machine and reads files that are already there. It has no telemetry, its web app loads nothing from the internet (fonts and icons are bundled), and its logs never hold message text or secrets.

There is one exception, and it is off until you set it up: a model can write the short brief of a session. See the next question.

## Can a model write the brief when I hand a session over?

Yes, if you want. By default the brief is made by rules on your machine. To let a model write it, add this to `~/.tether/config.toml` and restart Tether.ai:

```toml
[handoff]
summariser = "model"
provider = "anthropic"              # or "openai-compatible"
api_key_env = "ANTHROPIC_API_KEY"   # the name of the variable with your key, never the key
# model = "..."                     # needed for "openai-compatible"
# base_url = "http://localhost:11434/v1"   # needed for "openai-compatible"; this one is a local model
```

Each time, Tether.ai first shows the address, the model, how much text it is and what you chose to hide. Only the "Send it" button (or your "y" to `tether handoff <key> --print --model`) sends it, once. Your messages, the tool calls and their output are sent; thinking and pictures are not. When the model writes nothing, you keep the brief made by rules and see why.

The key is read from the variable when it is needed and is never stored or logged. In Docker, pass the variable to the container (`-e ANTHROPIC_API_KEY`), and use `http://host.docker.internal:11434/v1` for a model that runs on your machine (on Linux, also add `--add-host=host.docker.internal:host-gateway`).

## Can it change or break my agents' files?

Only when you apply a change. Tether.ai shows every change first (delete, rename, edit, fork, send to another agent or account, add a shared session), keeps a copy of the files, writes them, reads them back, and restores them if anything is wrong. You can take a change back for 5 seconds in the app, and for 30 days with `tether undo`. It refuses to change a session that was written to in the last 10 seconds, and says so in the preview when the agent is running. To allow no changes at all, start it with `tether serve --read-only` or set `TETHER_READ_ONLY=1`.

With Docker, the sample Compose file mounts your home folder read-only and the agent folders writable. That lets the container see every file in your home folder (`~/.ssh` too), but Tether.ai opens only the agents' own folders and files, and a test checks that. A container cannot see which programs run on your computer, so close Claude Desktop before you change one of its accounts, and restart an agent to see a changed session.

## Which agents does it read?

| Agent | Read | Delete, rename | Edit, fork | Take a session from another agent |
|---|---|---|---|---|
| Claude Code, Claude Desktop | yes | yes | yes | yes |
| Codex (CLI and ChatGPT desktop app) | yes | yes | yes | yes |
| OpenCode (CLI and desktop app), from 0.3 | yes | yes | yes | yes |
| Cursor CLI, from 0.3 | yes | yes | yes | yes |
| Antigravity, Antigravity CLI, from 0.3 | yes | yes | no | no |
| Cursor desktop app, from 0.3 | yes | no | no | no |

A session of any of them can be sent to one that takes sessions, or handed over as a brief. Where a change is not offered, it has not been shown to work in the real program, and Tether.ai does not guess with your files.

GitHub Copilot and Gemini CLI are not read yet. Each follows once its format is documented and tested. How each agent stores its data is in [the agent formats](formats/README.md).

## How do I go on with a session in another agent?

There are two ways, both on the session's page and in the terminal:

```bash
tether transfer 3f9a2c --to codex
tether handoff 3f9a2c --to codex
```

`transfer` sends the whole conversation as a new session. `handoff` starts a new session with a short brief: the goal, the last requests, the files, the commands and the last error. Use it when the conversation is long, or when the other agent takes no sessions: `tether handoff 3f9a2c --file` writes the brief as `HANDOFF.md` in the project folder. The first session stays as it is.

## What is a sync group?

A list of skills, or of MCP servers, that you want to be the same in several places, with one place as the source. Add one with **Sync groups → Add a group** on the Skills or MCP servers screen. Nothing runs by itself: the screen shows what differs, and **Fix drift** shows the change before it is made. The source wins, and nothing is deleted. A fix keeps the secret values a place already has.

```bash
tether skills sync --dry-run
tether mcp sync --dry-run
```

## Can several Claude Code profiles share one history?

Yes, from version 0.3. Close Claude Code in them, then use **Share history** on the Accounts screen, or:

```bash
tether accounts share-history ~/.claude ~/.claude-work --dry-run
tether accounts share-history ~/.claude ~/.claude-work
```

The sessions move into `~/.claude-shared/projects` (`--shared` names another folder), and each profile gets a link to it, so all of them list every session. `tether undo` gives each profile its own back; sessions made in the meantime go to the first profile you named. It needs all the folders on one file system, and it stops when two profiles hold different versions of one session. Tether.ai in Docker cannot do this, because the shared folder is not mounted there.

## Which systems does it run on?

Linux and macOS, with Python 3.11 or newer (`uvx` brings its own Python). Windows support is planned for version 1.0. The Docker image runs on `linux/amd64` and `linux/arm64`.

## Where does Tether.ai keep its own data?

In `~/.tether`, or the folder named by `TETHER_HOME`. It holds `config.toml` (your settings and sync groups), `index.db` (a search index that can be deleted at any time: it is rebuilt from your agents' files), `history.db` (the admin account and, from 0.2, the journal of changes) and `logs/`. The folder is private to your user.

```bash
tether doctor
tether index rebuild
```

The first shows where the data folder is; the second rebuilds the index from scratch, with the server stopped.

## Can I run two copies at the same time?

Give each its own data folder with `TETHER_HOME`, or run one at a time. On a Mac, a copy started with `uvx` and one in Docker cannot see each other's database locks. If they share `~/.tether`, they damage it: the notice "database disk image is malformed" appears, and sessions go missing from the list. Tether.ai refuses to start next to such a copy. Versions up to 0.2.0 do not check for this.

## The notice says "database disk image is malformed"

The search index is damaged. Your agents' sessions are not. Installing Tether.ai again does not help: the index is in the data folder, which stays.

Versions after 0.2.0 build the index again by themselves. If the notice stays, click **Rebuild the index** on it.

In 0.2.0 and before, stop every copy of Tether.ai, run one of these, and start one copy again:

```bash
uvx tether-hub index rebuild
```

```bash
docker compose run --rm --entrypoint tether tether index rebuild
```

Both keep the admin account and the undo history, which are in `history.db`.

## I forgot the admin password

Reset it on the machine Tether.ai runs on. Every browser is signed out.

```bash
tether admin reset-password
tether admin reset-password --generate
```

The first asks for the new password; the second makes one and prints it. With Docker, run it in the container: `docker compose exec tether tether admin reset-password`.

## Why do I need a password on my own machine?

Because any web page you visit can send requests to `127.0.0.1`. The sign-in, together with the checks on the `Host` and `Origin` headers, keeps other sites and other users of the machine out of your sessions. After five wrong passwords, each new attempt has to wait.

## A session shows the wrong account

Claude Code keeps the transcripts of every account in one folder. Tether.ai shows, in this order, the Claude Desktop account whose folder lists the session, then the account named inside the transcript, then the folder's own account. Each account is shown by its own name, with its e-mail and organization under it. An account that records no name (a Claude Desktop account the command line is not signed in to, for example) is called `Account1`, `Account2` and so on; its e-mail, when the agent keeps one, still tells it apart. Tether.ai does not let you rename accounts: it shows what the agents themselves record.

```bash
tether accounts list
```

## My sessions don't appear

Check what Tether.ai found:

```bash
tether doctor
tether list --agent claude
```

`tether doctor` lists the profiles it found and where it looked. Claude Code folders are found at `~/.claude`, any `~/.claude-*` folder with Claude content, and the folder in `CLAUDE_CONFIG_DIR`. Claude Desktop is read from `~/.config/Claude` on Linux and `~/Library/Application Support/Claude` on macOS; the sessions of its third-party inference mode, in the `Claude-3p` folder beside it, are shown as an account of their own. Codex, the CLI and the ChatGPT desktop app alike, is read from `~/.codex`, any `~/.codex-*` folder with Codex content, and the folder in `CODEX_HOME`. New and changed sessions appear by themselves within a few seconds while the server runs.

A session you archived in Claude Desktop or Codex is not in the list, and neither is a project whose sessions are all archived. Unarchive it there and it comes back. Search still finds it, and `tether list --archived` lists it.

## Why does Claude Code in the terminal list more sessions than Tether.ai?

No session is missing. Claude Code's own list in the terminal shows every session file saved for a folder. Tether.ai shows your active sessions, as Claude Desktop does, so it leaves out two kinds of files:

- **Archived sessions.** Archiving a session in Claude Desktop hides it there, but its file stays on disk and the terminal still lists it.
- **Older parts of a session.** Claude Desktop sometimes continues a session in a new file. Tether.ai shows one session, with its newest part; the terminal lists each file, so the same title can appear more than once.

To see the archived sessions too:

```bash
tether list --archived --all
```

## Docker: who owns the files, and why `TETHER_UID`?

The container runs as the user id and group id you give it, so the files it writes in `~/.tether` belong to you. Create `~/.tether` before the first start: a folder Docker creates for a mount belongs to root. The variables are `TETHER_UID` and `TETHER_GID` because `UID` is a read-only variable in Bash.

## Docker: the paths look like `/host-home/...`

They should not: the sample Compose file sets `TETHER_HOME_MAP` to `${HOME}=/host-home`, which shows every folder as it is on your machine, so resume commands work when you paste them in a terminal. If you wrote your own Compose file, add that variable.

## Can I open it from another machine?

Yes, but put a TLS reverse proxy (Caddy, nginx, Traefik) in front of it, and keep it bound to `127.0.0.1` behind the proxy. Then add the name you use to `[server] allowed_hosts` and the proxy's address to `[server] trusted_proxies` in `~/.tether/config.toml`. Listening on `0.0.0.0` directly works, with a warning, and every page still needs the admin sign-in, but the password would cross the network in clear text.

```bash
tether serve --host 127.0.0.1 --port 8765 --no-browser
```

## How do I report a bug or ask for a feature?

Open an issue at [github.com/tether-org-ai/tether-ai/issues](https://github.com/tether-org-ai/tether-ai/issues), with the output of `tether doctor` (it holds no secrets, but check it before you paste it). Report a security problem privately, as [the security policy](../SECURITY.md) explains.
