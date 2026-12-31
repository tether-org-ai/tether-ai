"""The adapter contract (SRS 9.2, SDD 5.1), read side.

Adapters read native files into domain models. They never write: they also return write plans
for the safe-write engine, which is the only code that changes an agent's files.
"""

import inspect
from collections.abc import Collection, Iterator
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from tether.adapters.sdk.forking import ForkDraft, ImportDraft
from tether.adapters.sdk.history import HistoryDraft
from tether.adapters.sdk.mcp_write import McpChange
from tether.domain.extensions import McpEntry, Skill
from tether.domain.identity import AccountInfo, Profile, SessionRef
from tether.domain.operations import FileAction, LiveStatus
from tether.domain.paths import PathRewrite
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession

Capability = Literal[
    "sessions.read",
    "sessions.write",
    "sessions.import-native",
    "skills.read",
    "skills.write",
    "mcp.read",
    "mcp.write",
    "accounts",
]
Scope = Literal["user", "project", "local"]

WRITE_CAPABILITIES: frozenset[str] = frozenset(
    {"sessions.write", "sessions.import-native", "skills.write", "mcp.write"}
)

SESSION_CHANGES = ("delete", "rename", "edit", "fork")
"""What a person can do to a session. An adapter has a `plan_<name>` method for each one it supports."""


@runtime_checkable
class AgentAdapter(Protocol):
    """What every adapter provides. Methods for a capability the adapter lacks may raise NotImplementedError."""

    id: str
    """The agent id this adapter serves (domain.identity.AgentId), e.g. "claude"."""
    tested_versions: list[str]
    """Agent versions this adapter was tested on (NFR-COMP-01). Newer ones become read-only."""
    capabilities: set[str]

    def detect(self) -> list[Profile]:
        """Find the profiles of this agent on this machine (folders and desktop accounts)."""
        ...

    def installed_version(self) -> str | None:
        """The agent's version, from `--version` or a version file, or None when it can't be told."""
        ...

    def is_live(self, profile: Profile) -> bool:
        """Whether the agent is running on this profile (FR-SAFE-03)."""
        ...

    def account(self, profile: Profile) -> AccountInfo | None:
        """Who owns the profile, from non-secret metadata only."""
        ...

    def list_sessions(self, profile: Profile) -> Iterator[SessionMeta]:
        """Sessions without parsing whole transcripts: first and last records, counts, file stamps."""
        ...

    def read_session(self, ref: SessionRef) -> UIRSession:
        """One session as UIR, keeping every native record it can't map."""
        ...

    def resume_command(self, ref: SessionRef) -> str:
        """A copyable shell command that resumes the session in its agent (FR-SES-06), or "" when no command can, as
        for a chat of a desktop app."""
        ...

    def list_skills(self, profile: Profile) -> list[Skill]: ...

    def read_mcp(self, profile: Profile) -> list[McpEntry]:
        """Every MCP server the profile's config files define, secrets as SecretStr."""
        ...

    def config_sources(self, profile: Profile) -> list[Path]:
        """Config files this profile reads for skills and MCP servers. Agents that share a file share a column."""
        ...


@runtime_checkable
class ListedReader(Protocol):
    """An adapter that has to search for a session to read it by its id, and can skip that for one it has just listed.
    A scan reads thousands in a row, and a search for each would make it slower the more there are."""

    def read_listed(self, profile: Profile, meta: SessionMeta) -> UIRSession:
        """What `read_session` gives, for a session `list_sessions` gave. One that has moved since is searched for."""
        ...


@runtime_checkable
class SessionWriter(Protocol):
    """An adapter that can say which files a session write touches. It returns actions and never writes (ADR-3);
    the engine snapshots, applies, checks and journals them."""

    def plan_delete(self, *metas: SessionMeta) -> list[FileAction]:
        """Everything that makes up these sessions of one profile: the transcripts, their pointers and side folders,
        their index entries. A file they share is in one action."""
        ...

    def plan_rename(self, meta: SessionMeta, title: str) -> list[FileAction]:
        """Give the session a new title where the agent stores one, keeping every other byte of its files."""
        ...

    def plan_edit(self, meta: SessionMeta, message: str, text: str, block: int) -> tuple[list[FileAction], str]:
        """Replace one text block of one message in place, keeping every other byte. Answers with the actions and the
        message's role. Raises `UnknownSelection` for an unknown message and `ValueError` when it has no such block."""
        ...

    def plan_fork(
        self,
        meta: SessionMeta,
        new_id: str,
        remove: set[str],
        trim: set[str],
        title: str | None,
        rewrite: PathRewrite | None = None,
    ) -> ForkDraft:
        """A new session with the same history, minus the messages in `remove` (with the calls and results that go
        with them) and with the tool outputs in `trim` replaced by a short note. The original is not touched. With
        `rewrite` the new session belongs to that other folder, and every path in it is rewritten (FR-SES-13). Raises
        `UnknownSelection` for ids that name nothing."""
        ...


@runtime_checkable
class SessionImporter(Protocol):
    """An adapter that can write a session from a package as a new native session (FR-SHR-04). Like every writer it
    returns actions and writes nothing."""

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """A new session in `profile`, for the project folder `cwd`. Raises `ImportRefused` when this agent cannot take
        the session (it came from another agent, or it holds nothing to write). `closing_note` is one more assistant
        message written after the conversation, when the plan has something to tell the person at its end."""
        ...


@runtime_checkable
class SessionReimporter(Protocol):
    """An adapter that can write a conversation over a session it made earlier from another agent's, instead of making
    a second one (FR-SES-11). Like every writer it returns actions and writes nothing."""

    def plan_reimport(
        self,
        session: UIRSession,
        profile: Profile,
        existing: SessionMeta,
        cwd: str,
        closing_note: str | None = None,
    ) -> ImportDraft:
        """`existing` rewritten from `session`: the same session id, so the agent lists one session and not two.
        Raises `ImportRefused` when there is no transcript of it left to replace."""
        ...


@runtime_checkable
class SessionStarter(Protocol):
    """An adapter for an agent that a shell command can start (FR-SES-12)."""

    def start_command(
        self, profile: Profile, folder: str, *, session: str | None = None, prompt: str | None = None
    ) -> str | None:
        """The command that starts the agent in the project folder `folder`, quoted for a POSIX shell. `session`: go
        on with this one (its native id) instead of a new one. `prompt`: what the agent is told first. None when this
        profile is not started from a shell, such as an account of a desktop app."""
        ...


@runtime_checkable
class ConversationStamper(Protocol):
    """An adapter for an agent that keeps sessions in a database: it can say whether a conversation is still what
    Tether.ai wrote, which for a file is its hash."""

    def conversation_stamp(self, meta: SessionMeta) -> str | None:
        """A fingerprint of the session's conversation as it is stored now, or None when it is gone."""
        ...


@runtime_checkable
class LiveReporter(Protocol):
    """An adapter that can say why an agent is in use, not only whether (optional: `is_live` is the fallback)."""

    def live_status(
        self,
        profile: Profile,
        *,
        in_container: bool = False,
        window: float = 10.0,
        ignore: Collection[Path] = (),
        sessions: Collection[str] | None = None,
    ) -> LiveStatus:
        """A process, a pid or lock file, or a file changed in the last `window` seconds. From a container the
        processes of the host cannot be seen (ADR-16). Files in `ignore` were last written by Tether.ai itself, so
        their fresh timestamp does not mean the agent is in use. With `sessions`, only use of those sessions counts
        (an empty collection: nothing existing is changed)."""
        ...


@runtime_checkable
class FileLister(Protocol):
    """An adapter whose sessions are in a few files of a folder that also holds much else, such as logs (optional: by
    default the whole folder of a profile is watched)."""

    def watched_files(self, profile: Profile) -> list[Path]:
        """The files that change when a session does. They need not exist yet."""
        ...


@runtime_checkable
class LinkFollower(Protocol):
    """An adapter whose profile also uses folders outside its own (optional): a shared history behind a link, or the
    projects Antigravity keeps beside its profiles."""

    def linked_folders(self, profile: Profile) -> list[Path]:
        """Those folders, by their real path. They are watched, and written like the profile's own."""
        ...


@runtime_checkable
class HistorySharer(Protocol):
    """An adapter whose profiles can keep one history between them (optional, SDD 10.4)."""

    def plan_share_history(self, profiles: list[Profile], shared: str | None) -> HistoryDraft:
        """What it takes for the profiles to share the folder `shared`, or the default one. Raises HistoryRefused."""
        ...


@runtime_checkable
class McpWriter(Protocol):
    """An adapter that can say which file changes set or delete MCP servers. It writes nothing (ADR-3)."""

    mcp_transports: frozenset[str]
    """The transports of servers it can run: Codex's is `stdio` only (FR-MCP-06)."""

    def plan_mcp(self, profile: Profile, changes: list[McpChange]) -> list[FileAction]:
        """One action per file changed. Raises `UnsupportedChange` with the reason when it cannot."""
        ...


@runtime_checkable
class SkillWriter(Protocol):
    """An adapter that says where its skills live and which front-matter fields it reads (FR-SKL-04, FR-SKL-05)."""

    skill_fields: frozenset[str]

    def skills_dir(self, profile: Profile, scope: str, project: Path | None) -> Path | None:
        """The folder holding skills of this scope, or None when the profile has none."""
        ...


def live_status_of(
    adapter: AgentAdapter,
    profile: Profile,
    *,
    in_container: bool = False,
    window: float = 10.0,
    ignore: Collection[Path] = (),
    sessions: Collection[str] | None = None,
) -> LiveStatus:
    """The adapter's live status, or one built from `is_live` when it cannot say more."""
    if isinstance(adapter, LiveReporter):
        parameters = inspect.signature(adapter.live_status).parameters
        extra: dict[str, Any] = {}
        if "ignore" in parameters:
            extra["ignore"] = ignore
        if "sessions" in parameters:
            extra["sessions"] = sessions
        return adapter.live_status(profile, in_container=in_container, window=window, **extra)
    return LiveStatus(live=adapter.is_live(profile), process_check=not in_container)
