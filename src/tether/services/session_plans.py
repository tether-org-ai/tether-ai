"""Plans that change one session (SDD 8, FR-SES-08 to 15). One builder per kind; adapters say which files they touch.

A builder turns a request into a WritePlan and writes nothing. The adapter lists the files (`plan_delete`...), and this
module adds what every plan needs: the guards on the profiles that hold the session, a preview a person can read, and
the check that runs after the write.
"""

import uuid
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionWriter
from tether.adapters.sdk.forking import UnknownSelection, repeats
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import AGENT_NAMES
from tether.domain.operations import FileAction, GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.domain.paths import PathRewrite
from tether.domain.session import SessionMeta
from tether.domain.transfer import user_words
from tether.domain.uir import TextBlock
from tether.engine.guards import PlanRefused
from tether.services import destinations, host_paths
from tether.services.reader import SessionUnreadable

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext


def _session_of(context: "WriteContext", params: dict[str, Any], change: str) -> tuple[SessionMeta, SessionWriter]:
    key = params.get("session")
    if not isinstance(key, str) or not key:
        raise PlanRefused("INVALID_REQUEST", 'Say which session: {"session": <key>}.')
    meta = context.session(key)
    adapter = context.adapter(meta.ref.agent)
    if not context.plans(meta.ref.agent, change):
        raise PlanRefused(
            "UNSUPPORTED", f"{AGENT_NAMES.get(meta.ref.agent, meta.ref.agent)} sessions cannot be changed yet."
        )
    return meta, cast(SessionWriter, adapter)


def _guards(meta: SessionMeta, *, changes_it: bool = True) -> list[GuardSpec]:
    """The profile that holds the session, and every Desktop account that lists it. In the profile the plan waits for
    the session's own transcript to be quiet, and for nothing when it only makes a new session, there or in an account:
    a running agent is a note on the plan, since the plan is snapshotted and can be undone."""
    profiles = dict.fromkeys([meta.ref.profile_id, *meta.listed_in])
    own = [meta.ref.native_id] if changes_it else []
    return [
        GuardSpec(
            agent=meta.ref.agent, profile_id=p, sessions=own if p == meta.ref.profile_id or not changes_it else None
        )
        for p in profiles
    ]


def _name(meta: SessionMeta) -> str:
    return meta.title or meta.ref.native_id


def _preview(action: FileAction, retention_days: int, in_database: bool) -> PreviewItem:
    if action.kind == "delete":
        return PreviewItem(
            path=action.path,
            change="delete",
            summary=f"Moved to the trash, kept for {retention_days} days. `tether undo` brings it back.",
        )
    if action.kind == "sqlite" and in_database:
        return PreviewItem(
            path=action.path,
            change="change",
            summary="Remove this session from the agent's database. `tether undo` brings it back.",
        )
    if action.kind == "sqlite":
        return PreviewItem(path=action.path, change="change", summary="Remove this session's row from the agent's list")
    return PreviewItem(path=action.path, change="change", summary="Take this session out of the agent's list")


def plan_delete(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    meta, adapter = _session_of(context, params, "delete")
    actions = adapter.plan_delete(meta)
    days = context.services.settings.safety.retention_days
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": "delete",
            "title": f"Delete “{_name(meta)}”",
            "actions": actions,
            "guards": _guards(meta),
            "verify": VerifySpec(sessions=[SessionCheck(ref=meta.ref, exists=False)]),
            "preview": [_preview(action, days, meta.in_database) for action in actions],
            "created_at": meta.updated_at,
        }
    )


def plan_rename(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    meta, adapter = _session_of(context, params, "rename")
    wanted = params.get("title")
    title = clean_title(wanted) if isinstance(wanted, str) else ""
    if not title:
        raise PlanRefused("INVALID_REQUEST", 'Give the session a name: {"title": <text>}.')
    actions = adapter.plan_rename(meta, title)
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": "rename",
            "title": f"Rename “{title}”",
            "actions": actions,
            "guards": _guards(meta),
            "verify": VerifySpec(sessions=[SessionCheck(ref=meta.ref, title=title)]),
            "preview": [
                PreviewItem(
                    path=a.path,
                    change="create" if a.kind == "create" else "change",
                    summary=f"Name the session “{title}”" if a.kind != "sqlite" else "Set the name in the agent's list",
                )
                for a in actions
            ],
            "created_at": meta.updated_at,
        }
    )


def _ids(params: dict[str, Any], key: str) -> set[str]:
    value = params.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise PlanRefused("INVALID_REQUEST", f"`{key}` is a list of ids.")
    return set(value)


def _first_prompt_left(context: "WriteContext", meta: SessionMeta, remove: set[str], words: list[str]) -> str | None:
    """The first thing the person typed that stays in the fork, as a title. More goes than was asked for (a tool call
    takes its result along), so each prompt is also compared with the `words` that went."""
    try:
        session = context.services.reader.read(meta)
    except SessionUnreadable:
        return None
    for message in session.messages:
        if message.role == "user" and message.id not in remove:
            said = user_words("\n".join(b.text for b in message.blocks if isinstance(b, TextBlock)))[0]
            if said.strip() and not repeats(said, words):
                return clean_title(said)
    return None


def _new_folder(
    context: "WriteContext", meta: SessionMeta, typed: object, remove: set[str]
) -> tuple[dict[str, PathRewrite], list[str]]:
    """How the fork's paths change when the person typed another folder for it (FR-SES-13), and the note about it."""
    if not isinstance(typed, str) or not typed.strip():
        return {}, []
    own = str(meta.cwd) if meta.cwd else None
    if typed == own:
        return {}, []
    folder = destinations.typed_folder(context.services.settings, typed)
    if own is None:
        raise PlanRefused("UNSUPPORTED", "This session has no working folder to change.")
    if folder == own:
        return {}, []
    rewrite = PathRewrite(own, folder)
    try:
        count = rewrite.mentions(context.services.reader.read(meta), without=remove)
    except SessionUnreadable as error:
        raise PlanRefused("SESSION_UNREADABLE", str(error)) from error
    return {"rewrite": rewrite}, [rewrite.note(count)]


def plan_fork(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """A copy of the session as a new one, with messages removed and tool outputs shortened if asked (FR-SES-09,
    FR-SES-10). The original is not in the plan's actions: it is never changed."""
    meta, adapter = _session_of(context, params, "fork")
    remove, trim = _ids(params, "remove"), _ids(params, "trim_outputs")
    wanted = params.get("title")
    title = (
        clean_title(wanted)
        if isinstance(wanted, str) and wanted.strip()
        else f"{meta.title or meta.ref.native_id} (fork)"
    )
    new_id = str(uuid.uuid4())
    rewrite, moved = _new_folder(context, meta, params.get("cwd"), remove)
    try:
        draft = adapter.plan_fork(meta, new_id, remove, trim, title, **rewrite)
    except UnknownSelection as error:
        raise PlanRefused("INVALID_REQUEST", f"Not in this session: {', '.join(error.ids)}.") from error
    named = isinstance(wanted, str) and bool(wanted.strip())
    if not named and repeats(meta.title or "", draft.words):  # the title was a prompt that is now removed
        title = f"{_first_prompt_left(context, meta, remove, draft.words) or 'Pruned session'} (fork)"
        draft = adapter.plan_fork(meta, new_id, remove, trim, title, **rewrite)
    draft = replace(draft, actions=host_paths.on_host(context.services.settings, draft.actions))
    saved = max(draft.tokens_before - draft.tokens_after, 0)
    summary = f"New session “{title}”: about {draft.tokens_after:,} tokens (estimated), was {draft.tokens_before:,}"
    if draft.removed_messages or draft.trimmed_outputs:
        summary += (
            f"; {draft.removed_messages} messages removed, {draft.trimmed_outputs} outputs shortened,"
            f" {saved:,} tokens saved"
        )
    preview = [
        PreviewItem(
            path=a.path,
            change="create" if a.kind == "create" else "change",
            summary=summary if i == 0 else "Add the fork to the agent's list",
        )
        for i, a in enumerate(draft.actions)
    ]
    plan = WritePlan.model_validate(
        {
            "id": "",
            "kind": "fork",
            "title": f"Fork “{meta.title or meta.ref.native_id}”",
            "actions": draft.actions,
            "guards": _guards(meta, changes_it=False),
            "verify": VerifySpec(
                sessions=[SessionCheck(ref=meta.ref.model_copy(update={"native_id": draft.native_id}), title=title)]
            ),
            "preview": preview,
            "warnings": [*moved, *draft.notes],
            "created_at": meta.updated_at,
        }
    )
    return plan


def plan_edit(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """Change the words of one message (FR-SES-14). A user message is yours to change; an assistant message can be
    changed too, with a warning, because the agent will read the changed words as its own."""
    meta, adapter = _session_of(context, params, "edit")
    message, text, block = params.get("message"), params.get("text"), params.get("block", 0)
    if not isinstance(message, str) or not message:
        raise PlanRefused("INVALID_REQUEST", 'Say which message: {"message": <id>}.')
    if not isinstance(text, str) or not text.strip():
        raise PlanRefused("INVALID_REQUEST", 'Give the new words: {"text": <text>}.')
    if not isinstance(block, int) or isinstance(block, bool) or block < 0:
        raise PlanRefused("INVALID_REQUEST", "`block` counts the message's text blocks from 0.")
    try:
        actions, role = adapter.plan_edit(meta, message, text, block)
    except UnknownSelection as error:
        raise PlanRefused("NOT_FOUND", f"No message {message} in this session.") from error
    except ValueError as error:
        raise PlanRefused("INVALID_REQUEST", str(error)) from error
    if role not in {"user", "assistant"}:
        raise PlanRefused("INVALID_REQUEST", "Only what you typed or what the assistant said can be changed.")
    warnings = (
        ["This is something the assistant said. It will read the new words as its own."] if role == "assistant" else []
    )
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": "edit",
            "title": f"Edit a message in “{meta.title or meta.ref.native_id}”",
            "actions": actions,
            "guards": _guards(meta),
            "verify": VerifySpec(sessions=[SessionCheck(ref=meta.ref)]),
            "preview": [
                PreviewItem(path=a.path, change="delete", summary=destinations.COMPRESSED_COPY)
                if a.kind == "delete"
                else PreviewItem(path=a.path, change="change", summary=f"Change the text of a {role} message")
                for a in actions
            ],
            "warnings": warnings,
            "created_at": meta.updated_at,
        }
    )


def register(builders: "dict[str, PlanBuilder]") -> None:
    table: dict[str, Callable[..., WritePlan]] = {
        "delete": plan_delete,
        "rename": plan_rename,
        "fork": plan_fork,
        "edit": plan_edit,
    }
    builders.update(table)
