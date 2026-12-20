"""The plan that sends a session to another agent as a new session there (SDD 9.2, FR-SES-11).

`{"session": <key>, "target": <profile id>, "cwd": <optional folder>, "title": <optional>}`. The source session is read
and never changed. The target agent writes the conversation in its own format; what could not be carried over is in the
plan's warnings (thinking, images, how tool calls were carried)."""

import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionImporter
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import AGENT_NAMES, SessionRef, session_key
from tether.domain.operations import GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.engine.guards import PlanRefused
from tether.services.reader import SessionUnreadable

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext


def _text(params: dict[str, Any], key: str) -> str | None:
    value = params.get(key)
    return value if isinstance(value, str) and value.strip() else None


def plan_transfer(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    key, target_id = _text(params, "session"), _text(params, "target")
    if key is None or target_id is None:
        raise PlanRefused("INVALID_REQUEST", 'Say which session and where: {"session": <key>, "target": <profile id>}.')
    meta = context.session(key)
    target = context.profile(target_id)
    if target.kind != "config-dir":
        raise PlanRefused("UNSUPPORTED", "A session is sent to an agent's own folder, not to a Desktop account.")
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
    folder = _text(params, "cwd") or (str(meta.cwd) if meta.cwd else None)
    if folder is None:
        raise PlanRefused("INVALID_REQUEST", 'The session has no working folder. Say which one: {"cwd": <folder>}.')
    notes: list[str] = []
    if session.cwd and folder != session.cwd:
        from tether.services.clones import rewrite_paths

        session = rewrite_paths(session, session.cwd, folder)
        notes.append(f"Paths under {meta.cwd} now point into {folder}.")
    if not Path(folder).is_dir():
        notes.append(f"{folder} is not a folder on this computer. {target_name} lists the session for that path.")
    title = clean_title(_text(params, "title") or f"{meta.title or meta.ref.native_id} (from {source_name})")
    try:
        draft = cast(SessionImporter, adapter).plan_import(session, target, folder, str(uuid.uuid4()), title)
    except ImportRefused as error:
        raise PlanRefused("UNSUPPORTED", str(error)) from error
    ref = SessionRef(agent=target.agent, profile_id=target.id, native_id=draft.native_id)
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": "transfer",
            "title": f"Send “{meta.title or meta.ref.native_id}” to {target_name}",
            "actions": draft.actions,
            "guards": [GuardSpec(agent=target.agent, profile_id=target.id, sessions=[])],
            "verify": VerifySpec(sessions=[SessionCheck(ref=ref, title=title)]),
            "preview": [
                PreviewItem(
                    path=a.path,
                    change="create" if a.kind == "create" else "change",
                    summary=(
                        f"New {target_name} session “{title}”, from {source_name}"
                        if a.kind == "create" and a.path.suffix == ".jsonl" and "session_index" not in a.path.name
                        else "Give the new session its name in the agent's list"
                    ),
                )
                for a in draft.actions
            ],
            "warnings": [*notes, *draft.notes, f"The original {source_name} session stays as it is."],
            "provenance": {"session_key": session_key(ref.agent, ref.profile_id, ref.native_id)},
            "created_at": meta.updated_at,
        }
    )


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders["transfer"] = plan_transfer
