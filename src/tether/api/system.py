"""System routes. /api/health needs no sign-in and reveals only the status and version (SDD 19.3)."""

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from tether import __version__
from tether.adapters.versions import installed
from tether.api.deps import IndexDep, ServicesDep
from tether.domain.identity import AGENT_NAMES
from tether.index.account import HELD_BY
from tether.index.repo import parse_iso
from tether.services.scanner import UNREAD

router = APIRouter(tags=["system"])


class Health(BaseModel):
    status: Literal["ok"]
    version: str


@router.get("/health")
def health() -> Health:
    return Health(status="ok", version=__version__)


@router.get("/openapi.json", include_in_schema=False)
def openapi_document(request: Request) -> dict[str, Any]:
    """The API description. It is behind the sign-in like the rest, and nothing is fetched from the internet."""
    document: dict[str, Any] = request.app.openapi()
    return document


class AdapterStatus(BaseModel):
    id: str
    name: str
    version: str | None
    """The agent's installed version, or null when it could not be told."""
    tested_versions: list[str]
    capabilities: list[str]
    writable: bool
    profiles: int
    warnings: list[str]


class StatusWarning(BaseModel):
    code: Literal["adapter_failed", "unreadable_sessions", "scan_failures", "scan_crashed", "watcher_degraded"]
    message: str
    agent: str | None = None


class ScanStatus(BaseModel):
    running: bool
    started_at: datetime | None
    finished_at: datetime | None
    sessions_read: int
    failures: int
    error: str | None


class IndexStatus(BaseModel):
    sessions: int
    """The sessions the list shows: without archived and hidden ones."""
    profiles: int
    """The profiles that hold at least one of those sessions."""
    last_full_scan: datetime | None
    last_change: datetime | None
    """When a session was last added or changed in the index."""
    scan: ScanStatus | None
    watcher: Literal["running", "degraded", "off"]


class SystemStatus(BaseModel):
    version: str
    read_only: bool
    writes_enabled: bool = False
    """Whether changes to agent files can be made at all: switched on, and the server not read-only."""
    adapters: list[AdapterStatus]
    warnings: list[StatusWarning]
    index: IndexStatus


@router.get("/system/status")
def system_status(request: Request, services: ServicesDep, conn: IndexDep) -> SystemStatus:
    """What the web app shows in its footer and on the welcome screen: versions, what is writable, what is wrong."""
    registry = services.registry
    profiles = {
        row["agent"]: row["n"] for row in conn.execute("SELECT agent, count(*) AS n FROM profiles GROUP BY agent")
    }
    warnings: list[StatusWarning] = []
    adapters: list[AdapterStatus] = []
    for adapter_id, loaded in registry.adapters.items():
        adapters.append(
            AdapterStatus(
                id=adapter_id,
                name=AGENT_NAMES.get(adapter_id, adapter_id),
                version=installed(loaded.adapter),
                tested_versions=list(loaded.adapter.tested_versions),
                capabilities=sorted(loaded.capabilities),
                writable=bool(loaded.capabilities & {"sessions.write", "skills.write", "mcp.write"}),
                profiles=profiles.get(adapter_id, 0),
                warnings=list(loaded.warnings),
            )
        )
    for name, why in sorted(registry.failures.items()):
        warnings.append(StatusWarning(code="adapter_failed", message=f"The {name} adapter is off: {why}", agent=name))
    unreadable = conn.execute("SELECT count(*) FROM sessions WHERE fingerprint LIKE ?", (UNREAD + "%",)).fetchone()[0]
    if unreadable:
        warnings.append(
            StatusWarning(
                code="unreadable_sessions",
                message=f"{unreadable} session(s) are listed but could not be read; they will be retried.",
            )
        )

    background = getattr(request.app.state, "background", None)
    scan: ScanStatus | None = None
    watcher: Literal["running", "degraded", "off"] = "off"
    if background is not None:
        state = background.state
        scan = ScanStatus(
            running=state.running,
            started_at=state.started_at,
            finished_at=state.finished_at,
            sessions_read=state.sessions_read,
            failures=state.failures,
            error=state.error,
        )
        if state.error:
            warnings.append(StatusWarning(code="scan_crashed", message=f"The last scan failed: {state.error}"))
        if state.failures:
            warnings.append(
                StatusWarning(
                    code="scan_failures", message=f"{state.failures} item(s) could not be read in the last scan."
                )
            )
        if background.watcher is not None:
            watcher = "degraded" if background.watcher.degraded else "running"
        if watcher == "degraded":
            warnings.append(
                StatusWarning(
                    code="watcher_degraded", message="File watching failed; the index is refreshed on a timer instead."
                )
            )
    last = conn.execute("SELECT value FROM meta WHERE key = 'last_full_scan'").fetchone()
    changed = conn.execute("SELECT max(indexed_at) FROM sessions").fetchone()[0]
    return SystemStatus(
        version=__version__,
        read_only=services.settings.read_only,
        writes_enabled=services.settings.enable_writes and not services.settings.read_only,
        adapters=adapters,
        warnings=warnings,
        index=IndexStatus(
            sessions=conn.execute("SELECT count(*) FROM sessions WHERE hidden = 0 AND archived = 0").fetchone()[0],
            profiles=conn.execute(
                "SELECT count(*) FROM profiles p WHERE EXISTS (SELECT 1 FROM sessions s "  # noqa: S608 - fixed SQL
                f"WHERE s.hidden = 0 AND s.archived = 0 AND {HELD_BY.replace('?', 'p.id')})"
            ).fetchone()[0],
            last_full_scan=parse_iso(last["value"]) if last else None,
            last_change=parse_iso(changed) if changed else None,
            scan=scan,
            watcher=watcher,
        ),
    )
