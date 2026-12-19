"""Packages someone sent (SDD 9.5, FR-SHR-03): upload one, see who it is from, and read the session before adding it
anywhere. Opening writes only to Tether.ai's own inbox folder."""

import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel

from tether.api.deps import IndexDep, ServicesDep
from tether.api.errors import ApiError
from tether.api.readonly import file_router
from tether.api.sessions import MESSAGE_PAGE, MessagePage, message_out, sibling_counts
from tether.domain.sharing import PackageManifest, RepoInfo
from tether.domain.uir_rules import active_path
from tether.services import clones, export, packages
from tether.services.packages import PackageError

router = APIRouter(tags=["packages"])
uploads = file_router(tags=["packages"])


class PackageOut(BaseModel):
    manifest: PackageManifest
    title: str | None
    opened_at: datetime | None


def _out(opened: packages.Opened) -> PackageOut:
    modified = (opened.folder / "manifest.json").stat().st_mtime
    return PackageOut(manifest=opened.manifest, title=opened.session.title, opened_at=datetime.fromtimestamp(modified))


def _load(services: ServicesDep, package_id: str) -> packages.Opened:
    try:
        return packages.load(services.data.inbox, package_id)
    except PackageError as error:
        raise ApiError("NOT_FOUND", str(error)) from None


@uploads.post(
    "/packages",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def upload(request: Request, services: ServicesDep) -> PackageOut:
    """Open a package: the file is the body of the request. It is checked, then unpacked into the inbox."""
    limit = services.settings.sharing.max_package_mb * 1024 * 1024
    services.data.inbox.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".upload-", dir=services.data.inbox)
    upload_path = Path(name)
    received = 0
    try:
        with os.fdopen(fd, "wb") as handle:
            async for chunk in request.stream():
                received += len(chunk)
                if received > limit:
                    raise ApiError("PACKAGE_TOO_LARGE", f"The package is larger than the {limit // 1048576} MB limit.")
                handle.write(chunk)
        try:
            opened = packages.open_package(
                upload_path, services.data.inbox, max_mb=services.settings.sharing.max_package_mb
            )
        except PackageError as error:
            raise ApiError("PACKAGE_INVALID", str(error)) from None
    finally:
        upload_path.unlink(missing_ok=True)
    return _out(opened)


@router.get("/packages")
def list_packages(services: ServicesDep) -> list[PackageOut]:
    out: list[PackageOut] = []
    for manifest in packages.listing(services.data.inbox):
        try:
            out.append(_out(packages.load(services.data.inbox, manifest.package_id)))
        except PackageError:
            continue
    return out


@router.get("/packages/{package_id}")
def get_package(package_id: str, services: ServicesDep) -> PackageOut:
    return _out(_load(services, package_id))


@router.get("/packages/{package_id}/messages")
def package_messages(
    package_id: str,
    services: ServicesDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MESSAGE_PAGE)] = MESSAGE_PAGE,
) -> MessagePage:
    """The session in the package, read-only, as the viewer draws any session."""
    session = _load(services, package_id).session
    path = active_path(session)
    siblings = sibling_counts(session)
    chunk = path[offset : offset + limit]
    end = offset + len(chunk)
    return MessagePage(
        items=[message_out(m, siblings) for m in chunk],
        total=len(path),
        offset=offset,
        next_offset=end if end < len(path) else None,
        prev_offset=max(0, offset - limit) if offset > 0 else None,
        focus=None,
    )


@router.get(
    "/packages/{package_id}/export",
    response_class=Response,
    responses={200: {"content": {"text/markdown": {}, "application/json": {}}}},
)
def export_package(package_id: str, services: ServicesDep, format: Literal["md", "uir"] = "md") -> Response:
    """Download the session of an opened package as Markdown or UIR JSON, like a session of an agent."""
    session = _load(services, package_id).session
    if format == "md":
        body, media, extension = export.to_markdown(session), "text/markdown; charset=utf-8", "md"
    else:
        body, media, extension = export.to_uir_json(session), "application/json", "uir.json"
    name = export.file_name(session, package_id, extension)
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class CloneProposal(BaseModel):
    repo: RepoInfo | None
    """The repository the sharer worked in; none when the folder was not a repository."""
    cwd: str | None
    """The sharer's working folder, as it appears in the session."""
    clones: list[clones.CloneState]
    """The folders on this computer with the same remote, the most recent first, each against the shared commit."""


@router.get("/packages/{package_id}/clones")
def find_clones(package_id: str, conn: IndexDep, services: ServicesDep) -> CloneProposal:
    """Where the package's repository lives on this computer (FR-SHR-05). Looks in the folders sessions ran in, the
    `[sharing] project_roots` and what is next to them; reads `.git/config` and asks git read-only questions."""
    opened = _load(services, package_id)
    repo = opened.manifest.repo
    if repo is None:
        return CloneProposal(repo=None, cwd=opened.manifest.cwd, clones=[])
    active: dict[Path, datetime | None] = {}
    for row in conn.execute(
        "SELECT cwd, max(updated_at) AS last FROM sessions WHERE cwd IS NOT NULL AND cwd != '' GROUP BY cwd"
    ):
        try:
            active[Path(row["cwd"])] = datetime.fromisoformat(row["last"])
        except ValueError:
            active[Path(row["cwd"])] = None
    found = clones.find_clones(repo, clones.candidates(active, services.settings.sharing.project_roots))
    return CloneProposal(
        repo=repo,
        cwd=opened.manifest.cwd,
        clones=[clones.commit_state(c.path, repo) for c in found],
    )
