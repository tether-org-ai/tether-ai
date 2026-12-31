"""Where a new session goes, for the plans that write one into an agent: a shared session (FR-SHR-04) and a session sent
from another agent (FR-SES-11). A Claude session lives in Claude Code's folder and shows in Claude Desktop only when an
account there has a pointer to it, so the plans say which of the two the person picked."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from tether.domain.identity import AGENT_NAMES, Profile
from tether.domain.operations import FileAction
from tether.engine.guards import PlanRefused
from tether.infra.settings import Settings
from tether.services import folders

if TYPE_CHECKING:
    from tether.services.writes import WriteContext


def name_of(target: Profile) -> str:
    """The agent as the person picked it: "Claude Code" or "Claude Desktop" for Claude, else the agent's name."""
    if target.agent == "claude":
        return "Claude Desktop" if target.kind == "desktop-account" else "Claude Code"
    return AGENT_NAMES.get(target.agent, target.agent)


def store_of(context: "WriteContext", target: Profile, transcript: FileAction | None) -> Profile:
    """The profile the index reads the new session from: the target, or for a Desktop account the folder that keeps its
    transcripts."""
    if target.kind != "desktop-account" or transcript is None:
        return target
    config_dirs = (p for p in context.profiles() if p.agent == target.agent and p.kind == "config-dir")
    return next((p for p in config_dirs if transcript.path.is_relative_to(p.root)), target)


def shows_in(context: "WriteContext", target: Profile) -> list[str]:
    """Where to look for the new session, when Claude Code and Claude Desktop can be mixed up."""
    if target.kind == "desktop-account":
        return ["It shows in this account's sidebar. If Claude Desktop is open, restart Claude Desktop to see it."]
    if any(p.agent == target.agent and p.kind == "desktop-account" for p in context.profiles()):
        return ["It goes to Claude Code and does not show in Claude Desktop. For that, pick a Claude Desktop account."]
    return []


def typed_folder(settings: Settings, typed: str) -> str:
    """The folder a person typed for a session, which has to exist. A folder nobody typed is only looked at
    (`missing_folder`)."""
    try:
        return folders.typed_folder(settings, typed)
    except folders.FolderRefused as error:
        raise PlanRefused("FOLDER_NOT_FOUND", str(error)) from error


def missing_folder(settings: Settings, folder: str, target: Profile) -> list[str]:
    """A note when the working folder is not on this computer. Nothing is said about one that cannot be seen."""
    path = folders.seen_at(settings, Path(folder))
    if path is None or path.is_dir():
        return []
    return [f"{folder} is not a folder on this computer. {name_of(target)} lists the session for that path."]


COMPRESSED_COPY = "Remove the compressed copy it replaces"
"""What the preview says when a session Codex had compressed is written again as a plain file."""


def sidebar_summary(action: FileAction) -> str | None:
    """What the preview says for a file that only lists the session: a pointer of a Desktop account, or a project of
    Antigravity."""
    if action.kind == "create" and action.path.suffix == ".json" and action.path.name.startswith("local_"):
        return "List the new session in the sidebar of this Claude Desktop account"
    if action.kind == "create" and action.path.parent.parts[-2:] == ("config", "projects"):
        name = json.loads(action.content or b"{}").get("name")
        return f"Add the project “{name}” to Antigravity, so the session is listed under it"
    return None


def transcript_in(actions: Sequence[FileAction]) -> FileAction | None:
    """The action that writes the conversation itself."""
    return next((a for a in actions if a.path.suffix == ".jsonl" and "session_index" not in a.path.name), None)


def conversation_in(actions: Sequence[FileAction]) -> FileAction | None:
    """The same, also for an agent that keeps its sessions in a database."""
    return transcript_in(actions) or next((a for a in actions if a.kind == "sqlite"), None)
