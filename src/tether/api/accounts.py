"""Accounts and jobs (SDD 11.3): the profiles of every agent with who owns them, and the state of a background job."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints

from tether.api.deps import IndexDep, ServicesDep
from tether.api.errors import ApiError
from tether.domain.identity import AGENT_NAMES
from tether.infra import config_file
from tether.infra.logs import get_logger
from tether.services.jobs import Job

log = get_logger(__name__)
router = APIRouter(tags=["accounts"])


class AccountOut(BaseModel):
    id: str
    agent: str
    agent_name: str
    kind: str
    """`config-dir` for a folder such as ~/.claude, `desktop-account` for one signed-in Desktop account."""
    root: str
    label: str | None
    """The name the user gave the profile."""
    email: str | None
    display_name: str | None
    account_uuid: str | None
    org_uuid: str | None
    agent_version: str | None
    writable: bool
    sessions: int


class AccountList(BaseModel):
    accounts: list[AccountOut]


def _accounts(conn: Any, only: str | None = None) -> list[AccountOut]:
    rows = conn.execute(
        "SELECT p.*, (SELECT count(*) FROM sessions s WHERE s.profile_id = p.id AND s.hidden = 0) AS sessions "
        "FROM profiles p WHERE (? IS NULL OR p.id = ?) ORDER BY p.agent, p.kind, p.id",
        (only, only),
    )
    return [
        AccountOut(
            id=r["id"],
            agent=r["agent"],
            agent_name=AGENT_NAMES.get(r["agent"], r["agent"]),
            kind=r["kind"],
            root=r["root"],
            label=r["label"],
            email=r["email"],
            display_name=r["display_name"],
            account_uuid=r["account_uuid"],
            org_uuid=r["org_uuid"],
            agent_version=r["agent_version"],
            writable=bool(r["writable"]),
            sessions=r["sessions"],
        )
        for r in rows
    ]


@router.get("/accounts")
def accounts(conn: IndexDep) -> AccountList:
    return AccountList(accounts=_accounts(conn))


Label = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class LabelChange(BaseModel):
    label: Label | None
    """The new name, or null (or an empty text) to remove it."""


@router.patch("/accounts/{profile_id:path}")
def label_account(profile_id: str, body: LabelChange, conn: IndexDep, services: ServicesDep) -> AccountOut:
    """Name a profile. The name goes into `config.toml`, so it survives a rebuilt index, and into the index now."""
    if not conn.execute("SELECT 1 FROM profiles WHERE id = ?", (profile_id,)).fetchone():
        raise ApiError("NOT_FOUND", "There is no profile with this id.")
    label = body.label or None
    try:
        config_file.set_label(services.settings.config_file, profile_id, label)
    except config_file.ConfigFileError as exc:
        raise ApiError("CONFIG_UNWRITABLE", str(exc)) from None
    if label is None:
        services.settings.labels.pop(profile_id, None)
    else:
        services.settings.labels[profile_id] = label
    conn.execute("UPDATE profiles SET label = ? WHERE id = ?", (label, profile_id))
    log.info("profile_labelled", profile=profile_id, cleared=label is None)
    return _accounts(conn, profile_id)[0]


class JobOut(BaseModel):
    id: str
    kind: str
    status: str
    progress: float
    message: str
    result: Any = None
    error: str | None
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
        created_at=job.created_at,
        finished_at=job.finished_at,
    )


@router.get("/jobs/{job_id}")
def get_job(job_id: str, services: ServicesDep) -> JobOut:
    job = services.jobs.get(job_id)
    if job is None:
        raise ApiError("NOT_FOUND", "There is no job with this id. Jobs are forgotten after a while and at restart.")
    return job_out(job)
