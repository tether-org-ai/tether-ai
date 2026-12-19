"""The plan that adds a package's session to an agent (SDD 9.5, FR-SHR-04, FR-SHR-05).

`{"package": <id>, "target": <profile id>, "cwd": <local folder>, "title": <optional>}`. The sharer's working folder is
swapped for `cwd` wherever it appears. From the same agent the native records are written back; from another agent it
waits for the transfer between agents (FR-SES-11)."""

import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionImporter
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import AGENT_NAMES, SessionRef, session_key
from tether.domain.operations import GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.engine.guards import PlanRefused
from tether.services import clones, packages
from tether.services.packages import PackageError

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext


def _text(params: dict[str, Any], key: str) -> str | None:
    value = params.get(key)
    return value if isinstance(value, str) and value.strip() else None


def plan_import(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    package_id, target_id = _text(params, "package"), _text(params, "target")
    if package_id is None or target_id is None:
        raise PlanRefused("INVALID_REQUEST", 'Say which package and where: {"package": <id>, "target": <profile id>}.')
    try:
        opened = packages.load(context.services.data.inbox, package_id)
    except PackageError as error:
        raise PlanRefused("NOT_FOUND", str(error)) from error
    target = context.profile(target_id)
    if target.kind != "config-dir":
        raise PlanRefused("UNSUPPORTED", "A session is added to an agent's own folder, not to a Desktop account.")
    adapter = context.adapter(target.agent)
    if not callable(getattr(adapter, "plan_import", None)):
        raise PlanRefused(
            "UNSUPPORTED", f"{AGENT_NAMES.get(target.agent, target.agent)} cannot take a shared session yet."
        )
    manifest, session = opened.manifest, opened.session
    notes: list[str] = []
    if manifest.source.agent != target.agent:
        was = AGENT_NAMES.get(manifest.source.agent, manifest.source.agent)
        to = AGENT_NAMES.get(target.agent, target.agent)
        raise PlanRefused(
            "UNSUPPORTED",
            f"This session was written by {was}. Adding it to {to} needs the transfer between agents, "
            "which is not here yet.",
        )
    wanted = _text(params, "cwd") or session.cwd
    if wanted is None:
        raise PlanRefused("INVALID_REQUEST", 'The session has no working folder. Say which one: {"cwd": <folder>}.')
    if session.cwd and wanted != session.cwd:
        session = clones.rewrite_paths(session, session.cwd, wanted)
        notes.append(f"Paths under {manifest.cwd} now point into {wanted}.")
    if not Path(wanted).is_dir():
        notes.append(f"{wanted} is not a folder on this computer. Claude Code lists the session for that path.")
    title = clean_title(_text(params, "title") or manifest.title or session.title or "Shared session")
    new_id = str(uuid.uuid4())
    try:
        draft = cast(SessionImporter, adapter).plan_import(session, target, wanted, new_id, title)
    except ImportRefused as error:
        raise PlanRefused("UNSUPPORTED", str(error)) from error
    ref = SessionRef(agent=target.agent, profile_id=target.id, native_id=new_id)
    key = session_key(ref.agent, ref.profile_id, ref.native_id)
    when = manifest.shared_at.date().isoformat()
    preview = [
        PreviewItem(
            path=a.path,
            change="create",
            summary=f"New session “{title}”, shared by {manifest.shared_by} on {when}",
        )
        for a in draft.actions
    ]
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": "import",
            "title": f"Add “{title}” to {AGENT_NAMES.get(target.agent, target.agent)}",
            "actions": draft.actions,
            "guards": [GuardSpec(agent=target.agent, profile_id=target.id)],
            "verify": VerifySpec(sessions=[SessionCheck(ref=ref, title=title)]),
            "preview": preview,
            "warnings": [*notes, *draft.notes],
            "provenance": {
                "package_id": manifest.package_id,
                "shared_by": manifest.shared_by,
                "shared_at": manifest.shared_at.isoformat(),
                "source_agent": manifest.source.agent,
                "repo_key": manifest.repo.remote_key if manifest.repo else "",
                "commit": manifest.repo.commit if manifest.repo else "",
                "session_key": key,
            },
            "created_at": manifest.shared_at,
        }
    )


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders["import"] = plan_import
