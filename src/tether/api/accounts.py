"""Accounts and jobs (SDD 11.3): the profiles of every agent with who owns them, and the state of a background job."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from tether.api.deps import IndexDep, ServicesDep
from tether.api.errors import ApiError
from tether.domain.identity import AGENT_NAMES
from tether.index.account import HELD_BY
from tether.services.jobs import Job

router = APIRouter(tags=["accounts"])


class AccountOut(BaseModel):
    id: str
    agent: str
    agent_name: str
    kind: str
    """`config-dir` for a folder such as ~/.claude, `desktop-account` for one signed-in Desktop account."""
    root: str
    title: str
    """What the profile is called on screen: its account's name, or `Account1`, `Account2`... with none."""
    email: str | None
    display_name: str | None
    """The account's own name, where the agent records it."""
    org_name: str | None
    """The organization the profile signs in to, where the agent records its name."""
    account_uuid: str | None
    org_uuid: str | None
    agent_version: str | None
    writable: bool
    """True when the agent supports changes and the app has writes on."""
    takes_sessions: bool
    """Whether a session of another agent, or a shared one, can be added here."""
    sessions: int


class AccountList(BaseModel):
    accounts: list[AccountOut]


def accounts_of(
    conn: Any,
    only: str | None = None,
    shown: Callable[[str], str] = str,
    writes_on: bool = True,
    takes_sessions: Callable[[str], bool] = lambda _agent: False,
) -> list[AccountOut]:
    """Every profile (or only one), with `shown` turning a folder into the path the user should see. A profile is
    writable when its agent can make changes and the app lets it (`writes_on`). Its sessions are counted as its agent
    lists them: without the archived ones, and in a config folder without those a Desktop account lists. In the full
    list a Desktop account folder with no session at all is left out until it has one (Claude Desktop creates such
    folders on a login switch)."""
    rows = conn.execute(
        "SELECT p.*, (SELECT count(*) FROM sessions s WHERE s.hidden = 0 AND s.archived = 0 "  # noqa: S608 - fixed SQL
        f"AND {HELD_BY.replace('?', 'p.id')}) AS sessions, "
        f"EXISTS (SELECT 1 FROM sessions s WHERE s.hidden = 0 AND {HELD_BY.replace('?', 'p.id')}) AS used "
        "FROM profiles p WHERE (? IS NULL OR p.id = ?) ORDER BY p.agent, p.kind, p.id",
        (only, only),
    )
    return [
        AccountOut(
            id=r["id"],
            agent=r["agent"],
            agent_name=AGENT_NAMES.get(r["agent"], r["agent"]),
            kind=r["kind"],
            root=shown(r["root"]),
            title=r["title"],
            email=r["email"],
            display_name=r["display_name"],
            org_name=r["org_name"],
            account_uuid=r["account_uuid"],
            org_uuid=r["org_uuid"],
            agent_version=r["agent_version"],
            writable=bool(r["writable"]) and writes_on,
            takes_sessions=takes_sessions(r["agent"]),
            sessions=r["sessions"],
        )
        for r in rows
        if only is not None or r["kind"] != "desktop-account" or r["used"]
    ]


@router.get("/accounts")
def accounts(conn: IndexDep, services: ServicesDep) -> AccountList:
    settings = services.settings
    return AccountList(
        accounts=accounts_of(
            conn,
            shown=settings.shown,
            writes_on=settings.enable_writes and not settings.read_only,
            takes_sessions=services.registry.takes_sessions,
        )
    )


class JobOut(BaseModel):
    id: str
    kind: str
    status: str
    progress: float
    message: str
    result: Any = None
    error: str | None
    error_code: str | None = None
    created_at: datetime
    finished_at: datetime | None


def job_out(job: Job) -> JobOut:
    return JobOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        progress=job.progress,
        message=job.message,
        result=job.result,
        error=job.error,
        error_code=job.error_code,
        created_at=job.created_at,
        finished_at=job.finished_at,
    )


@router.get("/jobs/{job_id}")
def get_job(job_id: str, services: ServicesDep) -> JobOut:
    job = services.jobs.get(job_id)
    if job is None:
        raise ApiError("NOT_FOUND", "There is no job with this id. Jobs are forgotten after a while and at restart.")
    return job_out(job)
