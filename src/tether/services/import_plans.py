"""The plan that adds a package's session to an agent (SDD 9.5, FR-SHR-04, FR-SHR-05).

`{"package": <id>, "target": <profile id>, "cwd": <local folder>, "title": <optional>}`. The sharer's working folder is
swapped for `cwd` wherever it appears, and `cwd` has to be on this computer. From the same agent the native records are
written back; from another agent the conversation is carried over (FR-SES-11). The target can be a Claude Desktop
account, which then lists the session."""

import uuid
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from tether.adapters.base import SessionImporter
from tether.adapters.sdk.forking import ImportRefused
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import SessionRef, session_key
from tether.domain.operations import GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.domain.uir_rules import broken_links
from tether.engine.guards import PlanRefused
from tether.services import clones, destinations, folders, host_paths, packages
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
    if broken_links(opened.session):
        raise PlanRefused(
            "PACKAGE_INVALID",
            "This package is damaged: the version of Tether.ai that made it broke the links between its messages, so "
            "most of the conversation would be lost. Ask the person who shared it to update Tether.ai and share the "
            "session again.",
        )
    target = context.profile(target_id)
    target_name = destinations.name_of(target)
    adapter = context.adapter(target.agent)
    if not context.takes_sessions(target.agent):
        raise PlanRefused("UNSUPPORTED", f"{target_name} cannot take a shared session yet.")
    manifest, session = opened.manifest, opened.session
    notes: list[str] = []
    typed, wanted = _text(params, "cwd"), session.cwd
    if typed is not None:
        try:
            wanted = folders.typed_folder(context.services.settings, typed)
        except folders.FolderRefused as error:
            raise PlanRefused("FOLDER_NOT_FOUND", str(error)) from error
    if wanted is None:
        raise PlanRefused("INVALID_REQUEST", 'The session has no working folder. Say which one: {"cwd": <folder>}.')
    if session.cwd and wanted != session.cwd:
        session = clones.rewrite_paths(session, session.cwd, wanted)
        notes.append(f"Paths under {manifest.cwd} now point into {wanted}.")
    notes += [
        *destinations.missing_folder(context.services.settings, wanted, target),
        *destinations.shows_in(context, target),
    ]
    title = clean_title(_text(params, "title") or manifest.title or session.title or "Shared session")
    new_id = str(uuid.uuid4())
    try:
        draft = cast(SessionImporter, adapter).plan_import(session, target, wanted, new_id, title)
    except ImportRefused as error:
        raise PlanRefused("UNSUPPORTED", str(error)) from error
    draft = replace(draft, actions=host_paths.on_host(context.services.settings, draft.actions))
    ref = SessionRef(agent=target.agent, profile_id=target.id, native_id=draft.native_id)
    written = destinations.conversation_in(draft.actions)
    store = destinations.store_of(context, target, written)
    # The index lists the session under the folder that keeps its transcript, so "Shared by" is remembered under that.
    key = session_key(ref.agent, store.id, ref.native_id)
    when = manifest.shared_at.date().isoformat()
    preview = [
        PreviewItem(
            path=a.path,
            change="create" if a.kind == "create" else "change",
            summary=destinations.sidebar_summary(a)
            or (
                f"New session “{title}”, shared by {manifest.shared_by} on {when}"
                if a.kind == "create" or a is written
                else "Give the new session its name in the agent's list"
            ),
        )
        for a in draft.actions
    ]
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": "import",
            "title": f"Add “{title}” to {target_name}",
            "actions": draft.actions,
            "guards": [
                GuardSpec(agent=target.agent, profile_id=profile_id, sessions=[])
                for profile_id in dict.fromkeys((target.id, store.id))
            ],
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
