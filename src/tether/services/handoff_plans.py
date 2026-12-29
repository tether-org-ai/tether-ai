"""The plans that hand work over with a short brief instead of the whole conversation (FR-SES-12, SDD 9.3).

`{"session": <key>, "target": <profile id>, "text": <optional edited brief>, "cwd": <optional folder>, "title":
<optional>}` starts a new session in the target, which may be the same agent, with the brief as its one message. The
source session is read and never changed."""

import uuid
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionImporter
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.text import clean_title
from tether.domain import handoff
from tether.domain.identity import SessionRef, session_key
from tether.domain.operations import GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.domain.session import SessionMeta
from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource
from tether.engine.guards import PlanRefused
from tether.services import destinations, host_paths
from tether.services.reader import SessionUnreadable
from tether.services.transfer_plans import project_of_worktree

if TYPE_CHECKING:
    from tether.services.container import Services
    from tether.services.writes import PlanBuilder, WriteContext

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


def _as_session(meta: SessionMeta, text: str, folder: str) -> UIRSession:
    now = meta.updated_at
    said = UIRMessage(id="brief", role="user", blocks=[TextBlock(text=text)])
    source = UIRSource(agent=WRITTEN_BY, native_id=meta.ref.native_id)
    return UIRSession(id="brief", source=source, cwd=folder, created_at=now, updated_at=now, messages=[said])


def plan_handoff(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    key, target_id = _given(params, "session"), _given(params, "target")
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
        provenance={"session_key": new_key, "source_key": meta.key, "target_profile_id": target.id},
        created_at=meta.updated_at,
    )


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders["handoff"] = plan_handoff
