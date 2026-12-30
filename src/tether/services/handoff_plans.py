"""The plans that hand work over with a short brief instead of the whole conversation (FR-SES-12, SDD 9.3).

`{"session": <key>, "target": <profile id>, "text": <optional edited brief>, "cwd": <optional folder>, "title":
<optional>}` starts a new session in the target, which may be the same agent, with the brief as its one message. The
source session is read and never changed.

`{"session": <key>, "output": "file", ...}` writes the brief to `HANDOFF.md` in the project folder instead: that is what
remains for an agent that cannot take a session."""

import difflib
import uuid
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionImporter, SessionStarter
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.text import clean_title
from tether.domain import handoff
from tether.domain.identity import Profile, SessionRef, session_key
from tether.domain.operations import FileAction, GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.domain.session import SessionMeta
from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource
from tether.engine.guards import PlanRefused
from tether.infra.fingerprint import state_of
from tether.services import destinations, host_paths
from tether.services.reader import SessionUnreadable
from tether.services.transfer_plans import project_of_worktree

if TYPE_CHECKING:
    from tether.services.container import Services
    from tether.services.writes import PlanBuilder, WriteContext

FILE_NAME = "HANDOFF.md"
WRITTEN_BY = "tether"
"""The agent a brief comes from: no agent's own records, so each one writes it as a new conversation."""


def brief_of(services: "Services", meta: SessionMeta) -> str:
    """The brief of a session, by rules. Nothing is written or sent."""
    try:
        return handoff.brief(services.reader.read(meta), meta.title)
    except SessionUnreadable as error:
        raise PlanRefused("SESSION_UNREADABLE", str(error)) from error


def _given(params: dict[str, Any], key: str) -> str | None:
    value = params.get(key)
    return value if isinstance(value, str) and value.strip() else None


def _text(context: "WriteContext", meta: SessionMeta, params: dict[str, Any]) -> str:
    """The brief as the person left it, or the one the rules make."""
    if "text" in params and _given(params, "text") is None:
        raise PlanRefused("INVALID_REQUEST", "The brief is empty. Write what the next session has to know.")
    typed = _given(params, "text")
    return f"{typed.strip()}\n" if typed is not None else brief_of(context.services, meta)


def _folder(context: "WriteContext", meta: SessionMeta, params: dict[str, Any]) -> str:
    """The project folder the work goes on in: the one that was typed, or the session's own."""
    own = str(meta.cwd) if meta.cwd else None
    typed = _given(params, "cwd")
    if typed is not None and typed != own:
        return destinations.typed_folder(context.services.settings, typed)
    folder = (project_of_worktree(own) if own and typed is None else None) or own
    if folder is None:
        raise PlanRefused("INVALID_REQUEST", 'The session has no working folder. Say which one: {"cwd": <folder>}.')
    return folder


def _start(
    context: "WriteContext", target: Profile, folder: str, prompt: str, session: str | None = None
) -> str | None:
    adapter = context.adapter(target.agent)
    if not isinstance(adapter, SessionStarter):
        return None
    return adapter.start_command(target, folder, session=session, prompt=prompt)


def _as_session(meta: SessionMeta, text: str, folder: str) -> UIRSession:
    now = meta.updated_at
    said = UIRMessage(id="brief", role="user", blocks=[TextBlock(text=text)])
    source = UIRSource(agent=WRITTEN_BY, native_id=meta.ref.native_id)
    return UIRSession(id="brief", source=source, cwd=folder, created_at=now, updated_at=now, messages=[said])


def _file_plan(context: "WriteContext", meta: SessionMeta, params: dict[str, Any]) -> WritePlan:
    """The brief as `HANDOFF.md` in the project folder. A file that is there already is shown as a diff."""
    if context.services.settings.home_map is not None:
        raise PlanRefused(
            "UNSUPPORTED",
            f"Tether.ai runs in a container, where your project folders are read-only, so it cannot write {FILE_NAME}. "
            "Copy the brief instead, or start a new session with it.",
        )
    folder = destinations.typed_folder(context.services.settings, _folder(context, meta, params))
    path = Path(folder) / FILE_NAME
    if path.is_dir():
        raise PlanRefused("UNSUPPORTED", f"{path} is a folder, so the brief cannot be written there.", [path])
    text, content = _text(context, meta, params), b""
    there = path.is_file()
    if there:
        content = path.read_bytes()
    target_id = _given(params, "target")  # only which agent's command is shown
    target = context.profile(target_id) if target_id is not None else None
    lines = difflib.unified_diff(
        content.decode(errors="replace").splitlines(), text.splitlines(), FILE_NAME, FILE_NAME, lineterm=""
    )
    start = None
    if target is not None:
        start = _start(context, target, folder, f"Read {FILE_NAME} and go on with the work it describes.")
    by_hand = []
    if target is not None and start is None:
        name = destinations.name_of(target)
        by_hand = [
            f"{name} has no command that starts a chat. Open the folder in {name} and ask it to read {FILE_NAME}."
        ]
    action = FileAction(
        kind="replace" if there else "create",
        path=path,
        content=text.encode(),
        expected_hash=state_of(path) if there else None,
    )
    return WritePlan(
        id="",
        kind="handoff",
        title=f"Write the brief of “{meta.title or meta.ref.native_id}” to {FILE_NAME}",
        actions=[action],
        guards=[],
        verify=VerifySpec(),
        preview=[
            PreviewItem(
                path=path,
                change="change" if there else "create",
                summary=f"Replace the {FILE_NAME} that is there" if there else "The brief, in the project folder",
                diff="\n".join(lines) or None,
            )
        ],
        warnings=[
            f"Git sees {FILE_NAME} as a file of the project. Delete it, or undo this, when the work goes on.",
            *by_hand,
            "The original session stays as it is.",
        ],
        next_command=start,
        projects=[Path(folder)],
        provenance={"source_key": meta.key},
        created_at=meta.updated_at,
    )


def plan_handoff(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    key, target_id = _given(params, "session"), _given(params, "target")
    if params.get("output", "session") not in ("session", "file"):
        raise PlanRefused("INVALID_REQUEST", 'The output is "session" or "file".')
    if key is not None and params.get("output") == "file":
        return _file_plan(context, context.session(key), params)
    if key is None or target_id is None:
        raise PlanRefused("INVALID_REQUEST", 'Say which session and where: {"session": <key>, "target": <profile id>}.')
    meta, target = context.session(key), context.profile(target_id)
    name = meta.title or meta.ref.native_id
    target_name = destinations.name_of(target)
    adapter = context.adapter(target.agent)
    if not context.takes_sessions(target.agent):
        raise PlanRefused(
            "UNSUPPORTED", f"{target_name} cannot take a session yet. Write the brief to a file, or copy it."
        )
    text, folder = _text(context, meta, params), _folder(context, meta, params)
    title = clean_title(_given(params, "title") or f"{name} (handoff)")
    try:
        draft = cast(SessionImporter, adapter).plan_import(
            _as_session(meta, text, folder), target, folder, str(uuid.uuid4()), title
        )
    except ImportRefused as error:
        raise PlanRefused("UNSUPPORTED", str(error)) from error
    draft = replace(draft, actions=host_paths.on_host(context.services.settings, draft.actions))
    ref = SessionRef(agent=target.agent, profile_id=target.id, native_id=draft.native_id)
    written = destinations.conversation_in(draft.actions)
    store = destinations.store_of(context, target, written)
    new_key = session_key(ref.agent, ref.profile_id, ref.native_id)
    return WritePlan(
        id="",
        kind="handoff",
        title=f"Hand “{name}” over to {target_name}",
        actions=draft.actions,
        guards=[
            GuardSpec(agent=target.agent, profile_id=profile_id, sessions=[])
            for profile_id in dict.fromkeys((target.id, store.id))
        ],
        verify=VerifySpec(sessions=[SessionCheck(ref=ref, title=title, messages=1)]),
        preview=[
            PreviewItem(
                path=action.path,
                change="create" if action.kind == "create" else "change",
                summary=f"New {target_name} session “{title}”, which starts with the brief"
                if action is written
                else destinations.sidebar_summary(action) or "Give the new session its name in the agent's list",
            )
            for action in draft.actions
        ],
        warnings=[
            f"The new session has one message, the brief ({len(text):,} characters), and not the whole conversation.",
            *destinations.missing_folder(context.services.settings, folder, target),
            *destinations.shows_in(context, target),
            "The original session stays as it is.",
        ],
        next_command=_start(context, target, folder, "Go on with the work in the brief above.", draft.native_id),
        provenance={"session_key": new_key, "source_key": meta.key, "target_profile_id": target.id},
        created_at=meta.updated_at,
    )


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders["handoff"] = plan_handoff
