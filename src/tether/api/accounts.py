"""Accounts and jobs (SDD 11.3): the profiles of every agent with who owns them, and the state of a background job."""

import sqlite3
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, StringConstraints

from tether.api.deps import IndexDep, ServicesDep
from tether.api.errors import ApiError
from tether.domain.identity import AGENT_NAMES
from tether.infra import config_file
from tether.infra.logs import get_logger
from tether.infra.settings import Settings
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
    org_name: str | None
    """The organization the profile signs in to, where the agent records its name."""
    account_uuid: str | None
    org_uuid: str | None
    agent_version: str | None
    writable: bool
    """True when the agent supports changes and the app has writes on."""
    sessions: int


class AccountList(BaseModel):
    accounts: list[AccountOut]


def accounts_of(
    conn: Any, only: str | None = None, shown: Callable[[str], str] = str, writes_on: bool = True
) -> list[AccountOut]:
    """Every profile (or only one), with `shown` turning a folder into the path the user should see. A profile is
    writable when its agent can make changes and the app lets it (`writes_on`)."""
    rows = conn.execute(
        "SELECT p.*, (SELECT count(*) FROM sessions s WHERE s.hidden = 0 AND (s.profile_id = p.id "
        "OR EXISTS (SELECT 1 FROM json_each(s.listed_in) j WHERE j.value = p.id))) AS sessions "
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
            label=r["label"],
            email=r["email"],
            display_name=r["display_name"],
            org_name=r["org_name"],
            account_uuid=r["account_uuid"],
            org_uuid=r["org_uuid"],
            agent_version=r["agent_version"],
            writable=bool(r["writable"]) and writes_on,
            sessions=r["sessions"],
        )
        for r in rows
    ]


@router.get("/accounts")
def accounts(conn: IndexDep, services: ServicesDep) -> AccountList:
    settings = services.settings
    return AccountList(
        accounts=accounts_of(conn, shown=settings.shown, writes_on=settings.enable_writes and not settings.read_only)
    )


Label = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


class LabelChange(BaseModel):
    label: Label | None
    """The new name, or null (or an empty text) to remove it."""


def relabel(conn: sqlite3.Connection, settings: Settings, profile_id: str, label: str | None) -> AccountOut | None:
    """Name a profile, or with None remove its name. The name goes into `config.toml`, so it survives a rebuilt
    index, and into the index now. None when there is no such profile; raises `ConfigFileError` when the file cannot
    be written."""
    if not conn.execute("SELECT 1 FROM profiles WHERE id = ?", (profile_id,)).fetchone():
        return None
    label = label or None
    config_file.set_label(settings.config_file, profile_id, label)
    if label is None:
        settings.labels.pop(profile_id, None)
    else:
        settings.labels[profile_id] = label
    conn.execute("UPDATE profiles SET label = ? WHERE id = ?", (label, profile_id))
    log.info("profile_labelled", profile=profile_id, cleared=label is None)
    return accounts_of(conn, profile_id, settings.shown, settings.enable_writes and not settings.read_only)[0]


@router.patch("/accounts/{profile_id:path}")
def label_account(profile_id: str, body: LabelChange, conn: IndexDep, services: ServicesDep) -> AccountOut:
    """Name a profile (SDD 11.3)."""
    try:
        changed = relabel(conn, services.settings, profile_id, body.label)
    except config_file.ConfigFileError as exc:
        raise ApiError("CONFIG_UNWRITABLE", str(exc)) from None
    if changed is None:
        raise ApiError("NOT_FOUND", "There is no profile with this id.")
    return changed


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
