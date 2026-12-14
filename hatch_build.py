"""Hatch build hook: put the built web app inside the wheel.

A wheel without its web app would install a server with no UI, so building a
regular wheel fails when web/dist is missing (run `make build`, which builds
the web app first). Editable installs (`uv sync`) skip the check: in
development the web app is served by Vite.
"""

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

WEB_DIST = Path("web") / "dist"
PACKAGE_TARGET = "tether/web/dist"


class WebAppBuildHook(BuildHookInterface):  # type: ignore[type-arg]  # noqa: RUF100
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if self.target_name != "wheel" or version == "editable":
            return
        dist = Path(self.root) / WEB_DIST
        if not (dist / "index.html").is_file():
            raise RuntimeError(
                f"{WEB_DIST}/index.html is missing: build the web app first "
                "(`make build`, or `pnpm --dir web build`) so the wheel ships its UI."
            )
        build_data["force_include"][str(dist)] = PACKAGE_TARGET
