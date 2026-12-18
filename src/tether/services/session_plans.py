"""Plans that change one session (SDD 8, FR-SES-08 to 15). One builder per kind; adapters say which files they touch.

A builder turns a request into a WritePlan and writes nothing. The adapter lists the files (`plan_delete`...), and this
module adds what every plan needs: the guards on the profiles that hold the session, a preview a person can read, and
the check that runs after the write.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionWriter
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import AGENT_NAMES
from tether.domain.operations import FileAction, GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.domain.session import SessionMeta
from tether.engine.guards import PlanRefused

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext


def _session_of(context: "WriteContext", params: dict[str, Any], method: str) -> tuple[SessionMeta, SessionWriter]:
    key = params.get("session")
    if not isinstance(key, str) or not key:
        raise PlanRefused("INVALID_REQUEST", 'Say which session: {"session": <key>}.')
    meta = context.session(key)
    adapter = context.adapter(meta.ref.agent)
    if not callable(getattr(adapter, method, None)):
        raise PlanRefused(
            "UNSUPPORTED", f"{AGENT_NAMES.get(meta.ref.agent, meta.ref.agent)} sessions cannot be changed yet."
        )
    return meta, cast(SessionWriter, adapter)


def _guards(meta: SessionMeta) -> list[GuardSpec]:
    """The profile that holds the session, and every Desktop account that lists it."""
    profiles = dict.fromkeys([meta.ref.profile_id, *meta.listed_in])
    return [GuardSpec(agent=meta.ref.agent, profile_id=profile) for profile in profiles]


def _name(meta: SessionMeta) -> str:
    return meta.title or meta.ref.native_id


def _preview(action: FileAction, retention_days: int) -> PreviewItem:
    if action.kind == "delete":
        return PreviewItem(
            path=action.path,
            change="delete",
            summary=f"Moved to the trash, kept for {retention_days} days. Restore it from History.",
        )
    if action.kind == "sqlite":
        return PreviewItem(path=action.path, change="change", summary="Remove this session's row from the agent's list")
    return PreviewItem(path=action.path, change="change", summary="Take this session out of the agent's list")


def plan_delete(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    meta, adapter = _session_of(context, params, "plan_delete")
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
            "preview": [_preview(action, days) for action in actions],
            "created_at": meta.updated_at,
        }
    )


def plan_rename(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    meta, adapter = _session_of(context, params, "plan_rename")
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


def register(builders: "dict[str, PlanBuilder]") -> None:
    table: dict[str, Callable[..., WritePlan]] = {"delete": plan_delete, "rename": plan_rename}
    builders.update(table)
