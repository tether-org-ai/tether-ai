"""The plan that sends a session to another agent as a new session there (SDD 9.2, FR-SES-11).

`{"session": <key>, "target": <profile id>, "cwd": <optional folder>, "title": <optional>}`. The source session is read
and never changed. The target agent writes the conversation in its own format; what could not be carried over is in the
plan's warnings (thinking, images, how tool calls were carried)."""

import hashlib
import os
import re
import subprocess
import uuid
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionImporter, SessionReimporter
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import AGENT_NAMES, SessionRef, session_key
from tether.domain.operations import FileAction, GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.engine.guards import PlanRefused
from tether.infra.fingerprint import state_of
from tether.services import host_paths, transfers
from tether.services.reader import SessionUnreadable

if TYPE_CHECKING:
    from tether.domain.identity import Profile
    from tether.domain.session import SessionMeta
    from tether.services.writes import PlanBuilder, WriteContext


def _text(params: dict[str, Any], key: str) -> str | None:
    value = params.get(key)
    return value if isinstance(value, str) and value.strip() else None


UPDATE_WINDOW = 20.0
"""Seconds a session made earlier must have been quiet before it is written over: longer than the usual window, since
the whole conversation is replaced."""

_WORKTREE = re.compile(r"^(?P<repo>.+?)[/\\]\.claude[/\\]worktrees[/\\][^/\\]+[/\\]?$")


def project_of_worktree(folder: str) -> str | None:
    """The project folder of a session that ran in a Claude Code worktree (`<repo>/.claude/worktrees/<name>`), or None
    for any other folder, a folder inside the worktree included. When the worktree is still there, git has to agree
    that it belongs to that project: its common git folder is `<repo>/.git` (read only, `git rev-parse
    --git-common-dir`)."""
    found = _WORKTREE.match(folder)
    if found is None:
        return None
    repo = found.group("repo")
    if Path(folder).is_dir():
        try:
            done = subprocess.run(  # noqa: S603 - fixed arguments, no shell
                ["git", "-C", folder, "rev-parse", "--git-common-dir"],  # noqa: S607
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
                env={"GIT_OPTIONAL_LOCKS": "0", "PATH": os.environ.get("PATH", "")},
            )
        except (OSError, subprocess.SubprocessError):
            return repo
        common = done.stdout.strip()
        if done.returncode == 0 and common:
            where = Path(common) if Path(common).is_absolute() else Path(folder) / common
            if where.resolve() != (Path(repo) / ".git").resolve():
                return None
    return repo


def _is_rollout(action: FileAction) -> bool:
    return action.path.suffix == ".jsonl" and "session_index" not in action.path.name


def _earlier(
    context: "WriteContext", source_key: str, target_profile: str, adapter: object
) -> "tuple[SessionMeta, bool] | None":
    """The session an earlier transfer of this session made in this profile, if the adapter can write over it and it is
    still there, and whether it was continued since (its transcript is not what Tether.ai wrote)."""
    if not isinstance(adapter, SessionReimporter):
        return None
    with context.services.history() as conn:
        found = transfers.previous(conn, source_key, target_profile)
    if found is None:
        return None
    try:
        meta = context.session(found.target_key)
    except PlanRefused:
        return None
    transcript = next((s.path for s in meta.sources if s.role == "transcript" and s.path.is_file()), None)
    if transcript is None:
        return None
    return meta, state_of(transcript) != found.content_hash


def _guarded(context: "WriteContext", target: "Profile", rollout: FileAction | None) -> list[str]:
    """The profiles the plan touches: the target, and for a Desktop account the folder that keeps its transcripts, which
    is the one the index reads the new session from."""
    found = [target.id]
    if target.kind == "desktop-account" and rollout is not None:
        store = next(
            (
                p
                for p in context.profiles()
                if p.agent == target.agent and p.kind == "config-dir" and rollout.path.is_relative_to(p.root)
            ),
            None,
        )
        if store is not None:
            found.append(store.id)
    return found


def plan_transfer(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    key, target_id = _text(params, "session"), _text(params, "target")
    if key is None or target_id is None:
        raise PlanRefused("INVALID_REQUEST", 'Say which session and where: {"session": <key>, "target": <profile id>}.')
    meta = context.session(key)
    target = context.profile(target_id)
    source_name = AGENT_NAMES.get(meta.ref.agent, meta.ref.agent)
    target_name = AGENT_NAMES.get(target.agent, target.agent)
    if target.agent == meta.ref.agent:
        raise PlanRefused(
            "UNSUPPORTED", f"This is already a {source_name} session. To copy it, fork it; to move it, use its account."
        )
    adapter = context.adapter(target.agent)
    if not callable(getattr(adapter, "plan_import", None)):
        raise PlanRefused("UNSUPPORTED", f"{target_name} cannot take a session from another agent yet.")
    try:
        session = context.services.reader.read(meta)
    except SessionUnreadable as error:
        raise PlanRefused("SESSION_UNREADABLE", str(error)) from error
    own = str(meta.cwd) if meta.cwd else None
    folder = _text(params, "cwd") or (project_of_worktree(own) if own else None) or own
    if folder is None:
        raise PlanRefused("INVALID_REQUEST", 'The session has no working folder. Say which one: {"cwd": <folder>}.')
    notes: list[str] = []
    closing_note: str | None = None
    if session.cwd and folder != session.cwd:
        from tether.services.clones import rewrite_paths

        was = session.cwd
        session = rewrite_paths(session, was, folder)
        notes.append(f"Paths under {was} now point into {folder}.")
        closing_note = (
            f"This conversation was transferred from {source_name} to {target_name}. "
            f"The working folder changed from {was} to {folder}."
        )
        notes.append("A note at the end of the conversation says the working folder changed.")
    if not Path(folder).is_dir():
        notes.append(f"{folder} is not a folder on this computer. {target_name} lists the session for that path.")
    title = clean_title(_text(params, "title") or f"{meta.title or meta.ref.native_id} (from {source_name})")
    earlier = _earlier(context, meta.key, target.id, adapter)
    cautions: list[str] = []
    try:
        if earlier is None:
            draft = cast(SessionImporter, adapter).plan_import(
                session, target, folder, str(uuid.uuid4()), title, closing_note=closing_note
            )
        else:
            draft = cast(SessionReimporter, adapter).plan_reimport(
                session, target, earlier[0], folder, closing_note=closing_note
            )
            title = earlier[0].title or title
            notes.append(f"It was sent before: the {target_name} session made then is updated, not a second one.")
            if earlier[1]:
                cautions.append(
                    f"The {target_name} session was continued after it was sent. Sending again replaces what was said "
                    f"there since; Undo in History brings it back."
                )
    except ImportRefused as error:
        raise PlanRefused("UNSUPPORTED", str(error)) from error
    draft = replace(draft, actions=host_paths.on_host(context.services.settings, draft.actions))
    ref = SessionRef(agent=target.agent, profile_id=target.id, native_id=draft.native_id)
    rollout = next((a for a in draft.actions if _is_rollout(a)), None)
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": "transfer",
            "title": (
                f"Send “{meta.title or meta.ref.native_id}” to {target_name}"
                if earlier is None
                else f"Update the {target_name} session made from “{meta.title or meta.ref.native_id}”"
            ),
            "actions": draft.actions,
            "guards": [
                GuardSpec(
                    agent=target.agent,
                    profile_id=profile_id,
                    sessions=[] if earlier is None else [draft.native_id],
                    window_seconds=None if earlier is None else UPDATE_WINDOW,
                )
                for profile_id in _guarded(context, target, rollout)
            ],
            "verify": VerifySpec(sessions=[SessionCheck(ref=ref, title=title)]),
            "preview": [
                PreviewItem(
                    path=a.path,
                    change="create" if a.kind == "create" else "change",
                    summary=(
                        (
                            f"New {target_name} session “{title}”, from {source_name}"
                            if earlier is None
                            else f"Write the conversation again over the {target_name} session “{title}”"
                        )
                        if _is_rollout(a)
                        else (
                            f"List the new session in the sidebar of {target_name} Desktop account"
                            if a.path.suffix == ".json"
                            else "Give the new session its name in the agent's list"
                        )
                    ),
                )
                for a in draft.actions
            ],
            "warnings": [*notes, *draft.notes, f"The original {source_name} session stays as it is."],
            "cautions": cautions,
            "provenance": {
                "session_key": session_key(ref.agent, ref.profile_id, ref.native_id),
                "source_key": meta.key,
                "target_profile_id": target.id,
                "target_key": session_key(ref.agent, ref.profile_id, ref.native_id),
                **(
                    {}
                    if rollout is None or rollout.content is None
                    else {"content_hash": hashlib.sha256(rollout.content).hexdigest()}
                ),
            },
            "created_at": meta.updated_at,
        }
    )


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders["transfer"] = plan_transfer
