"""Serve the built web app (web/dist, shipped inside the wheel as tether/web/dist).

Every path outside /api returns a file from the build when it exists, and
index.html otherwise, so client-side routes (/sessions/...) work on reload.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import tether

PACKAGED_WEB_DIST = Path(tether.__file__).parent / "web" / "dist"


def mount_web_app(app: FastAPI, dist: Path) -> None:
    root = dist.resolve()
    index = root / "index.html"
    if (root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index)
