"""Plans that move or copy a Claude Desktop session to another account (SDD 8, FR-ACC-04, FR-ACC-07).

Both need a target account: `{"session": <key>, "target": <profile id>}`. A session that more than one account lists
also needs `"from"`, the account to take it from."""

from typing import TYPE_CHECKING, Any

from tether.domain.identity import AGENT_NAMES, Profile
from tether.domain.operations import FileAction, GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.domain.session import SessionMeta
from tether.engine.guards import PlanRefused
from tether.services.session_plans import _name, _session_of

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext


def _text(params: dict[str, Any], key: str) -> str | None:
    value = params.get(key)
    return value if isinstance(value, str) and value else None


def _accounts(context: "WriteContext", meta: SessionMeta, params: dict[str, Any]) -> tuple[Profile, Profile]:
    """The account the session leaves (or is copied from) and the one it goes to."""
    target_id = _text(params, "target")
    if target_id is None:
        raise PlanRefused("INVALID_REQUEST", 'Say which account: {"target": <profile id>}.')
    target = context.profile(target_id)
    if target.kind != "desktop-account":
        raise PlanRefused("UNSUPPORTED", "Only a Claude Desktop account can take a session from another account.")
    holders = list(dict.fromkeys([meta.ref.profile_id, *meta.listed_in]))
    wanted = _text(params, "from")
    if wanted is not None:
        holders = [wanted]
    accounts = [p for p in (context.profile(h) for h in holders) if p.kind == "desktop-account"]
    if len(accounts) != 1:
        raise PlanRefused(
            "INVALID_REQUEST",
            'This session is not in exactly one Claude Desktop account. Say which: {"from": <profile id>}.'
            if accounts
            else "This session is not in a Claude Desktop account, so there is nothing to move or copy.",
        )
    source = accounts[0]
    if source.id == target.id:
        raise PlanRefused("INVALID_REQUEST", "The session is already in this account.")
    return source, target


def _who(profile: Profile) -> str:
    account = profile.account
    return (account.display_name if account else None) or (account.email if account else None) or profile.id


def _org_warning(source: Profile, target: Profile) -> list[str]:
    a, b = source.account, target.account
    if a and b and a.org_uuid and b.org_uuid and a.org_uuid != b.org_uuid:
        return [
            "The two accounts belong to different organizations. Their rules may not allow this session there.",
            "Claude cannot reuse the session's earlier thinking in the other organization. It may show a notice, and "
            "the next replies may be slower and use more tokens. The conversation itself is not changed.",
        ]
    return []


def _plan(kind: str, title: str, meta: SessionMeta, **fields: Any) -> WritePlan:
    return WritePlan.model_validate({"id": "", "kind": kind, "title": title, "created_at": meta.updated_at, **fields})


def _guards(meta: SessionMeta, *profiles: Profile, sessions: list[str]) -> list[GuardSpec]:
    """Only these sessions of the accounts are touched, so only they count: a copy makes a new one (`[]`), a move
    changes this one. A Claude Desktop or Claude Code that is open is a caution, not a reason to stop."""
    return [
        GuardSpec(agent=meta.ref.agent, profile_id=profile_id, sessions=sessions)
        for profile_id in dict.fromkeys(p.id for p in profiles)
    ]


def plan_move(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    meta, adapter = _session_of(context, params, "plan_account_move")
    source, target = _accounts(context, meta, params)
    if target.id in meta.listed_in or target.id == meta.ref.profile_id:
        raise PlanRefused("INVALID_REQUEST", f"{_who(target)} already lists this session.")
    try:
        actions: list[FileAction] = adapter.plan_account_move(meta, source, target)  # type: ignore[attr-defined]
    except FileExistsError as error:
        raise PlanRefused("INVALID_REQUEST", str(error)) from error
    preview = [
        PreviewItem(
            path=a.path,
            change="create" if a.kind == "create" else "delete",
            summary=f"The session appears in {_who(target)}"
            if a.kind == "create"
            else f"The session leaves {_who(source)}",
        )
        for a in actions
    ]
    return _plan(
        "account_move",
        f"Move “{_name(meta)}” to {_who(target)}",
        meta,
        actions=actions,
        guards=_guards(meta, source, target, sessions=[meta.ref.native_id]),
        verify=VerifySpec(sessions=[SessionCheck(ref=meta.ref.model_copy(update={"profile_id": target.id}))]),
        preview=preview,
        warnings=_org_warning(source, target),
    )


def plan_copy(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    meta, adapter = _session_of(context, params, "plan_account_copy")
    source, target = _accounts(context, meta, params)
    try:
        draft = adapter.plan_account_copy(meta, source, target)  # type: ignore[attr-defined]
    except FileNotFoundError as error:
        raise PlanRefused("NOT_FOUND", str(error)) from error
    preview = [
        PreviewItem(
            path=a.path,
            change="create",
            summary=f"A copy of the session for {_who(target)}"
            if a.path.suffix == ".json"
            else "The conversation, under a new id",
        )
        for a in draft.actions
    ]
    ref = meta.ref.model_copy(update={"profile_id": target.id, "native_id": draft.new_cli_id})
    return _plan(
        "account_copy",
        f"Copy “{_name(meta)}” to {_who(target)} ({AGENT_NAMES.get(meta.ref.agent, meta.ref.agent)})",
        meta,
        actions=draft.actions,
        guards=_guards(meta, target, sessions=[]),
        verify=VerifySpec(sessions=[SessionCheck(ref=ref)]),
        preview=preview,
        warnings=[*_org_warning(source, target), *draft.notes],
    )


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders.update({"account_move": plan_move, "account_copy": plan_copy})
