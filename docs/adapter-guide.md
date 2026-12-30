# Writing an adapter (draft)

An adapter teaches Tether.ai one agent: where its files are, how to read its sessions, skills and MCP servers, and who owns each profile. This guide is a draft for contributors; the reference is [the SDD, section 5](SDD.md#5-adapter-framework), and the Claude adapter in `src/tether/adapters/claude/` is the worked example.

## The rules

- **One adapter per session store.** If two apps share one transcript folder (Claude Code and Claude Desktop do), one adapter reads both and labels each session with the surface it ran in.
- **Read only.** An adapter opens files read-only and SQLite databases with `mode=ro`. It never writes; from version 0.2 it returns write plans, and the engine applies them.
- **Never a credential.** Every file an adapter opens goes through the deny-list in `tether.adapters.sdk.guard`: reading a login file such as `.credentials.json` or `auth.json` raises.
- **Fast listing.** `list_sessions` reads the first and last records and counts lines; it never parses a whole transcript.
- **Keep what you don't understand.** `read_session` maps what it can into the UIR (the neutral session format in `tether.domain.uir`) and keeps every other native record, so nothing is lost.
- **Formats first.** Before any code, the agent's report in [`docs/formats/`](formats/README.md) says where each file is and what each record means, checked on a real install.

## The contract

An adapter is a class that satisfies the `AgentAdapter` protocol in `src/tether/adapters/base.py`:

| Member | What it does |
|---|---|
| `id`, `tested_versions`, `capabilities` | The agent id (`claude`), the agent versions the adapter was tested on, and what it can do: `sessions.read`, `skills.read`, `mcp.read`, `accounts` in version 0.1 |
| `detect()` | The profiles on this machine: config folders and desktop accounts, each with an id such as `claude:~/.claude` |
| `installed_version()` | The agent's version, or `None` when it cannot be told |
| `account(profile)` | Who owns a profile, from non-secret metadata only |
| `list_sessions(profile)` | One `SessionMeta` per session: title, project, times, counts, models, surfaces, and the files behind it |
| `read_session(ref)` | One session as a `UIRSession` |
| `read_listed(profile, meta)` | Optional: the same, for a session `list_sessions` has just given. Add it when `read_session` has to search for the session, because a scan reads thousands in a row |
| `resume_command(ref)` | The shell command that resumes the session in its agent |
| `list_skills(profile)`, `read_mcp(profile)`, `config_sources(profile)` | Skills, MCP servers (secrets as `SecretStr`) and the config files they come from |
| `is_live(profile)` | Whether the agent is running on this profile (used by the writes of version 0.2) |

The adapter takes the home folder it looks under, the environment and the platform in its constructor, so tests can point it at a fixture home and pin the platform.

## Registering it

Adapters are found through the `tether.adapters` entry-point group. The Claude adapter is registered in `pyproject.toml`:

```toml
[project.entry-points."tether.adapters"]
claude = "tether.adapters.claude:Adapter"
```

At start-up the registry imports each entry point, builds the adapter and calls `detect()`. An adapter that fails is switched off and reported in `tether doctor` and the web app; it never stops the app. An agent newer than every version in `tested_versions` loses its write capabilities and shows a warning, so a format change can never be written over.

## The helpers

`tether.adapters.sdk` holds what every adapter needs:

| Module | For |
|---|---|
| `jsonl` | Read a JSONL transcript as a stream, with byte offsets and a tolerated half-written last line |
| `sqlite` | Read a database with an allow-list of tables, leaving no file next to it (`read_tables`), and build the statements of a plan (`insert_row`) |
| `frontmatter` | Read the YAML front matter of a `SKILL.md` |
| `guard` | The credential deny-list every read goes through |
| `contract` | The shared tests every adapter must pass |

## Fixtures

Tests never read your real home. Each agent has fixture homes under `tests/fixtures/home/<agent>/<version>/`, made from real sessions with `tether dev scrub`, which replaces text with filler of the same shape, hashes ids consistently, swaps emails and paths, drops secrets, and refuses to finish if anything private is left:

```bash
tether dev scrub ~/.claude /tmp/claude-scrubbed --home ~
```

Read what it wrote before you commit it. The `fixture_home` pytest fixture copies a fixture home into a temporary home for one test.

## Tests

Subclass `AdapterContract` from `tether.adapters.sdk.contract` with your adapter and a profile, as `tests/adapters/claude/test_contract.py` does. The contract checks the declared capabilities and profiles, stable and unique session keys, metadata that matches the session, that every session reads into a valid UIR, a resume command that names the session, that reading leaves the files untouched, that no secret value appears in any output, and that skills and MCP servers are listed. Then add tests for what is particular to your agent.

An adapter that writes also subclasses `WriteContract` from `tests/api/write_contract.py`, as `tests/api/test_database_agent.py` does for a fake agent with every session in one database. It deletes, renames, edits and forks a session and sends one each way, each time through the plan, the engine and the check after it, and compares the agent's folder before the change with the folder after its undo. A database that also holds credentials gets actions with `private=True`: its snapshot keeps the changed rows and never a copy of the file. An agent without a transcript file per session also has `conversation_stamp`, so a session that was sent before and continued since is noticed.

An agent that a shell command can start also has `start_command` (`SessionStarter` in `tether.adapters.base`): a handoff ends with it. Build it with `command_line` from `tether.adapters.sdk.shell`, which quotes the folder and the text.

## Checklist for a new agent

1. The format report in `docs/formats/<agent>.md`, from a real install.
2. A scrubbed fixture home in `tests/fixtures/home/<agent>/<version>/`.
3. The adapter package in `src/tether/adapters/<agent>/`, its entry point in `pyproject.toml`, and the agent id and name in `tether.domain.identity`.
4. The contract test and the adapter's own tests.
5. The agent's row in the README's agent table and its mounts in `docker/compose.yaml`.
