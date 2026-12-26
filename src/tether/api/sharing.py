"""Share a session as a `.tether` package (SDD 9.5, FR-SHR-01, FR-SHR-02, FR-SHR-07).

Three steps: a check, which says what the package would carry (who it is from, the repository, the pictures), a count of
the text the person wants to hide, and the download. None changes anything in an agent's folder."""

import getpass
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from tether.api.deps import IndexDep, ServicesDep
from tether.api.errors import ApiError
from tether.api.readonly import file_router
from tether.domain.sharing import MAX_HIDDEN_TEXTS, HiddenText, RepoInfo, TextCount
from tether.index import listing
from tether.services import export, sharing
from tether.services.packages import PackageError
from tether.services.reader import SessionUnreadable

router = APIRouter(tags=["sharing"])
downloads = file_router(tags=["sharing"])


class ShareCheck(BaseModel):
    shared_by: str
    """The name the package will carry: the setting, else `git config user.name`, else the account's user name."""
    cwd: str | None
    repo: RepoInfo | None
    media: list[str]
    """The picture files that would be put in the package."""


class FindRequest(BaseModel):
    texts: list[HiddenText] = Field(min_length=1, max_length=MAX_HIDDEN_TEXTS)


class FindOut(BaseModel):
    found: list[TextCount]
    """One count for each text, in the order they were sent. The texts are not repeated."""


class ShareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    """A page of an older version sends `hide`, the ids of values it listed. Ignoring that would hide nothing."""

    shared_by: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=2000)
    hide_texts: list[HiddenText] = Field(default_factory=list, max_length=MAX_HIDDEN_TEXTS)
    """The texts to replace everywhere in the package. Nothing else is hidden."""


def _session(key: str, conn: IndexDep, services: ServicesDep):  # type: ignore[no-untyped-def]
    item = listing.get_listed(conn, key)
    if item is None:
        raise ApiError("NOT_FOUND", "There is no session with this key.")
    try:
        return item, services.reader.read(item.meta)
    except SessionUnreadable as exc:
        raise ApiError("SESSION_UNREADABLE", str(exc)) from None


def _login_name() -> str:
    """The user's login. A container runs as the host's user id, which has no entry in its passwd file: then there is no
    name to give, and the person types one in the dialog."""
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return "me"


def _name(services: ServicesDep, cwd: Path | None) -> str:
    return services.settings.sharing.display_name.strip() or sharing.git_user_name(cwd) or _login_name()


@router.get("/sessions/{key}/share/check")
def check(key: str, conn: IndexDep, services: ServicesDep) -> ShareCheck:
    _, session = _session(key, conn, services)
    cwd = Path(session.cwd) if session.cwd else None
    return ShareCheck(
        shared_by=_name(services, cwd),
        cwd=session.cwd,
        repo=sharing.repo_info(cwd),
        media=sharing.media_paths(session),
    )


@router.post("/sessions/{key}/share/find")
def find(key: str, body: FindRequest, conn: IndexDep, services: ServicesDep) -> FindOut:
    """How often each text is in what the package would carry. It is a POST so that no text is ever in an address."""
    _, session = _session(key, conn, services)
    repo = sharing.repo_info(Path(session.cwd)) if session.cwd else None
    return FindOut(found=sharing.count_texts(session, body.texts, repo))


@downloads.post(
    "/sessions/{key}/share",
    response_class=Response,
    responses={200: {"content": {"application/zip": {}}}},
)
def share(key: str, body: ShareRequest, conn: IndexDep, services: ServicesDep) -> Response:
    """The session as a `.tether` package, to download."""
    _, session = _session(key, conn, services)
    cwd = Path(session.cwd) if session.cwd else None
    try:
        package = sharing.build_package(
            session,
            shared_by=(body.shared_by or "").strip() or _name(services, cwd),
            note=(body.note or "").strip() or None,
            hide=body.hide_texts,
            repo=sharing.repo_info(cwd),
        )
    except PackageError as error:
        raise ApiError("PACKAGE_INVALID", str(error)) from None
    name = export.file_name(session, key, "tether")
    return Response(
        package.content, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
