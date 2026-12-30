"""The plan that lets Claude Code profiles share one history (SDD 10.4, FR-ACC-05).

`{"profiles": [<profile id>, ...], "shared": <folder, optional>}`. It changes whole profiles, so a running Claude Code
refuses it, and it is refused from a container, where the shared folder is not mounted.
"""

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tether.adapters.base import HistorySharer
from tether.adapters.sdk.history import HistoryDraft, HistoryRefused, Join
from tether.domain.operations import GuardSpec, PreviewItem, VerifySpec, WritePlan
from tether.engine.guards import PlanRefused

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext

KIND = "history_share"
AGENT = "claude"


def device_of(path: Path) -> int:
    """The file system a path is on, or would be made on."""
    return next(p for p in (path, *path.parents) if p.exists()).stat().st_dev


def plan_share(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    if os.environ.get("TETHER_CONTAINER") == "1":
        raise PlanRefused(
            "UNSUPPORTED",
            "Shared history cannot be set up from Docker: the shared folder is not mounted there. Install Tether.ai on "
            "this computer and run `tether accounts share-history`.",
        )
    ids, wanted = params.get("profiles"), params.get("shared")
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise PlanRefused("INVALID_REQUEST", 'Say which profiles: {"profiles": [<profile id>, ...]}.')
    profiles = [context.profile(i) for i in ids]
    adapter = context.adapter(AGENT)
    if any(p.agent != AGENT for p in profiles) or not isinstance(adapter, HistorySharer):
        raise PlanRefused("UNSUPPORTED", "Only Claude Code profiles can share a history.")
    try:
        draft = adapter.plan_share_history(profiles, wanted if isinstance(wanted, str) else None)
    except HistoryRefused as refused:
        raise PlanRefused("INVALID_REQUEST", str(refused)) from None
    _one_file_system(draft)
    guards = [GuardSpec(agent=AGENT, profile_id=i) for i in dict.fromkeys(ids)]
    _all_closed(context, guards)
    return WritePlan(
        id="",
        kind=KIND,
        title=f"Share one history between {len(guards)} Claude Code profiles",
        actions=draft.actions,
        guards=guards,
        verify=VerifySpec(sessions=draft.checks),
        preview=[_preview(context, draft, join) for join in draft.joins],
        warnings=draft.warnings,
        cautions=draft.cautions,
        gather=draft.gather,
        projects=[draft.shared, draft.set_aside],
        created_at=context.services.writes.clock(),
    )


def _one_file_system(draft: HistoryDraft) -> None:
    for join in draft.joins:
        if device_of(join.projects) != device_of(draft.shared):
            raise PlanRefused(
                "UNSUPPORTED",
                f"{join.projects} and {draft.shared} are not on one file system, so the history cannot be moved "
                "there. Choose a shared folder on the same disk.",
            )


def _all_closed(context: "WriteContext", guards: list[GuardSpec]) -> None:
    for guard in guards:
        status = context.services.writes.live(guard)
        if status.live:
            raise PlanRefused(
                "LIVE_TARGET",
                f"{'; '.join(status.reasons)}. Close Claude Code in every one of these profiles before you share their "
                "history.",
            )


def _files(count: int) -> str:
    return f"{count} file{'' if count == 1 else 's'}"


def _preview(context: "WriteContext", draft: HistoryDraft, join: Join) -> PreviewItem:
    shared = context.services.settings.shown(draft.shared)
    summary = f"Moves {_files(join.moved)} into {shared}, then links projects/ to that folder."
    if join.set_aside:
        summary += f" {_files(join.set_aside)} the shared folder already has are set aside."
    return PreviewItem(path=join.projects, change="change", summary=summary)


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders[KIND] = plan_share
