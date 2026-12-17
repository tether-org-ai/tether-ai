"""Skills are folders with a SKILL.md, the same shape for every agent that has them (SDD 10.1)."""

import os
from pathlib import Path
from typing import Literal

from tether.adapters.sdk.frontmatter import parse
from tether.adapters.sdk.guard import is_denied
from tether.domain.extensions import Skill, skill_content_hash
from tether.domain.identity import AgentId

MAX_SKILL_FILE_BYTES = 5 * 1024 * 1024


def _files(folder: Path) -> list[tuple[str, bytes]]:
    files: list[tuple[str, bytes]] = []
    for current, dirs, names in os.walk(folder, followlinks=False):
        dirs.sort()
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or is_denied(path):
                continue
            try:
                if path.stat().st_size > MAX_SKILL_FILE_BYTES:
                    continue
                files.append((path.relative_to(folder).as_posix(), path.read_bytes()))
            except OSError:
                continue
    return files


def skills_in(
    base: Path, agent: AgentId, profile_id: str, scope: Literal["global", "project"], project: Path | None = None
) -> list[Skill]:
    """The skills directly under `base`. Folders without a SKILL.md, such as hidden system folders, are skipped."""
    found: list[Skill] = []
    if not base.is_dir():
        return found
    for folder in sorted(base.iterdir()):
        marker = folder / "SKILL.md"
        if not folder.is_dir() or not marker.is_file():
            continue
        try:
            front, _ = parse(marker.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        description = front.get("description")
        found.append(
            Skill(
                agent=agent,
                profile_id=profile_id,
                scope=scope,
                project=project,
                name=str(front.get("name") or folder.name),
                description=" ".join(description.split()) if isinstance(description, str) else None,
                path=folder,
                content_hash=skill_content_hash(_files(folder)),
                frontmatter=front,
            )
        )
    return found
