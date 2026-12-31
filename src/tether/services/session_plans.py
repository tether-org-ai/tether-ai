"""Plans that change one session (SDD 8, FR-SES-08 to 15). One builder per kind; adapters say which files they touch.

A builder turns a request into a WritePlan and writes nothing. The adapter lists the files (`plan_delete`...), and this
module adds what every plan needs: the guards on the profiles that hold the session, a preview a person can read, and
the check that runs after the write.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionWriter
from tether.adapters.sdk.forking import ImportRefused, UnknownSelection, repeats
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


MOST_AT_ONCE = 100
"""One page of the list (SDD 8.9)."""


def keys_of(params: dict[str, Any]) -> list[str]:
    """The sessions a request for several names, each once."""
    keys = params.get("sessions")
    if not isinstance(keys, list) or not keys or not all(isinstance(key, str) and key for key in keys):
        raise PlanRefused("INVALID_REQUEST", 'Say which sessions: {"sessions": [<key>, ...]}.')
    unique = list(dict.fromkeys(keys))
    if len(unique) > MOST_AT_ONCE:
        raise PlanRefused("INVALID_REQUEST", f"That is {len(unique)} sessions. Choose {MOST_AT_ONCE} or fewer.")
    return unique


def _guards(meta: SessionMeta, *, changes_it: bool = True) -> list[GuardSpec]:
    """The profile that holds the session, and every Desktop account that lists it. In the profile the plan waits for
    the session's own transcript to be quiet, and for nothing when it only makes a new session, there or in an account:
    a running agent is a note on the plan, since the plan is snapshotted and can be undone."""
    holders = [meta.ref.profile_id, *meta.history_profiles]  # any of these may have the session open
    profiles = dict.fromkeys([*holders, *meta.listed_in])
    own = [meta.ref.native_id] if changes_it else []
    return [
        GuardSpec(agent=meta.ref.agent, profile_id=p, sessions=own if p in holders or not changes_it else None)
        for p in profiles
    ]


def _name(meta: SessionMeta) -> str:
    return meta.title or meta.ref.native_id


def _preview(action: FileAction, retention_days: int, in_database: bool, whose: str | None = None) -> PreviewItem:
    """`whose`: which session or how many the file is about, when the plan deletes several."""
    if action.kind == "delete":
        kept = f"to the trash, kept for {retention_days} days. `tether undo` brings it back."
        summary = f"{whose} goes {kept}" if whose else f"Moved {kept}"
        return PreviewItem(path=action.path, change="delete", summary=summary)
    if action.kind == "sqlite" and in_database:
        summary = f"Remove {whose or 'this session'} from the agent's database. `tether undo` brings it back."
    elif action.kind == "sqlite":
        summary = (
            f"Remove {whose} from the agent's list" if whose else "Remove this session's row from the agent's list"
        )
    else:
        summary = f"Take {whose or 'this session'} out of the agent's list"
    return PreviewItem(path=action.path, change="change", summary=summary)


def _delete_plan(
    metas: Sequence[SessionMeta], title: str, actions: list[FileAction], preview: list[PreviewItem]
) -> WritePlan:
    return WritePlan(
        id="",
        kind="delete",
        title=title,
        actions=actions,
        guards=_merged(metas),
        verify=VerifySpec(sessions=[SessionCheck(ref=meta.ref, exists=False) for meta in metas]),
        preview=preview,
        created_at=metas[0].updated_at,
    )


def plan_delete(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """One session (`{"session": <key>}`), or several as one change with one undo (`{"sessions": [<key>, ...]}`)."""
    if "sessions" in params:
        return _plan_delete_many(context, params)
    meta, adapter = _session_of(context, params, "delete")
    actions = adapter.plan_delete(meta)
    days = context.services.settings.safety.retention_days
    preview = [_preview(action, days, meta.in_database) for action in actions]
    return _delete_plan([meta], f"Delete “{_name(meta)}”", actions, preview)


def _merged(metas: Sequence[SessionMeta]) -> list[GuardSpec]:
    """The guards of all the sessions, one for each profile: its own sessions in one list, and one more when it is an
    account that lists some of them."""
    own: dict[str, GuardSpec] = {}
    listing: dict[str, GuardSpec] = {}
    for guard in (guard for meta in metas for guard in _guards(meta)):
        if guard.sessions is None:
            listing[guard.profile_id] = guard
        else:
            before = own.get(guard.profile_id)
            ids = [*(before.sessions or [] if before else []), *guard.sessions]
            own[guard.profile_id] = guard.model_copy(update={"sessions": ids})
    return [*own.values(), *listing.values()]


def _in_use(context: "WriteContext", metas: Sequence[SessionMeta]) -> list[SessionMeta]:
    """The sessions that cannot be changed now. Each profile is looked at once, and session by session only when
    something in it is in use."""
    busy = [guard for guard in _merged(metas) if context.in_use(guard)]
    listing = {guard.profile_id for guard in busy if guard.sessions is None}
    own = {guard.profile_id for guard in busy if guard.sessions is not None}
    return [
        meta
        for meta in metas
        if listing.intersection(meta.listed_in)
        or (
            meta.ref.profile_id in own
            and any(context.in_use(guard) for guard in _guards(meta) if guard.sessions is not None)
        )
    ]


def _plan_delete_many(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """All of them or none, except those that are in use when the plan is made: they are left out and named, so that
    one busy session does not hold back the others (FR-SES-16)."""
    metas = [_session_of(context, {"session": key}, "delete")[0] for key in keys_of(params)]
    busy = _in_use(context, metas)
    ready = [meta for meta in metas if meta not in busy]
    if not ready:
        raise PlanRefused("LIVE_TARGET", "All of these sessions are in use. Try again when their agents are done.")
    by_profile: dict[tuple[str, str], list[SessionMeta]] = {}
    for meta in ready:
        by_profile.setdefault((meta.ref.agent, meta.ref.profile_id), []).append(meta)
    days = context.services.settings.safety.retention_days
    actions: dict[Path, FileAction] = {}
    preview: list[PreviewItem] = []
    for (agent, _profile), group in by_profile.items():
        owner = {path: meta for meta in group for source in meta.sources for path in _beside(source.path)}
        adapter = cast(SessionWriter, context.adapter(agent))
        for action in adapter.plan_delete(*group):
            if action.path in actions:
                continue  # an account's file that two profiles name
            actions[action.path] = action
            mine = owner.get(action.path)
            whose = f"“{_name(mine)}”" if mine else "One session" if action.kind == "delete" else _several(len(group))
            preview.append(_preview(action, days, group[0].in_database, whose))
    title = f"Delete “{_name(ready[0])}”" if len(ready) == 1 else f"Delete {len(ready)} sessions"
    plan = _delete_plan(ready, title, list(actions.values()), preview)
    if not busy:
        return plan
    names = ", ".join(f"“{_name(meta)}”" for meta in busy)
    return plan.with_cautions(f"Left out, because {'it is' if len(busy) == 1 else 'they are'} in use: {names}.")


def _several(count: int) -> str:
    return "one session" if count == 1 else f"these {count} sessions"


def _beside(path: Path) -> tuple[Path, Path]:
    """A session's file and the side folder with the same name."""
    return path, path.with_suffix("")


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
    except ImportRefused as error:  # the adapter says why it can't make this copy
        raise PlanRefused("UNSUPPORTED", str(error)) from error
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
            summary=summary if i == 0 else destinations.sidebar_summary(a) or "Add the fork to the agent's list",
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
