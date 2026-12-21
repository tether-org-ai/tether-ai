"""Paths Tether.ai writes into an agent's own files must be the ones the agent sees, which is the host's (SDD 19, the
Docker image). The adapters see the mounted home (`/host-home/...`); a row in Codex's database that names a rollout by
that path points at nothing on the host, and Codex then neither lists the session nor opens it."""

from collections.abc import Sequence

from tether.domain.operations import FileAction
from tether.infra.settings import Settings


def on_host(settings: Settings, actions: Sequence[FileAction]) -> list[FileAction]:
    """The actions with each database parameter that is exactly the path of a file the plan writes turned into the
    host's path for it. Nothing changes outside a container."""
    if settings.home_map is None:
        return list(actions)
    written = {str(a.path): settings.shown(a.path) for a in actions if a.kind in ("create", "replace")}
    out: list[FileAction] = []
    for action in actions:
        if action.kind == "sqlite" and action.sql:
            statements = [
                (text, tuple(written.get(p, p) if isinstance(p, str) else p for p in params))
                for text, params in action.sql
            ]
            action = action.model_copy(update={"sql": statements})
        out.append(action)
    return out
