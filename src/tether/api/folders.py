"""Browse the folders of this computer, to pick the one a shared session belongs to (FR-SHR-05)."""

from typing import Annotated

from fastapi import APIRouter, Query

from tether.api.deps import ServicesDep
from tether.api.errors import ApiError
from tether.services import folders

router = APIRouter(tags=["folders"])


@router.get("/folders")
def list_folders(services: ServicesDep, path: Annotated[str | None, Query()] = None) -> folders.FolderListing:
    """The folders in `path`, or in the home folder. Names only; no file is listed or read."""
    try:
        return folders.listing(services.settings, path)
    except folders.NotAbsolute as error:
        raise ApiError("INVALID_REQUEST", str(error)) from None
    except folders.FolderRefused as error:
        raise ApiError("NOT_FOUND", str(error)) from None
