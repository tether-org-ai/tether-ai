"""Skills are folders with a SKILL.md, the same shape for every agent that has them (SDD 10.1)."""

import contextlib
import os
from pathlib import Path
from typing import Any

from tether.adapters.sdk.frontmatter import parse
from tether.adapters.sdk.guard import is_denied
from tether.domain.extensions import Skill, SkillScope, skill_content_hash
from tether.domain.identity import AgentId

MAX_SKILL_FILE_BYTES = 5 * 1024 * 1024


Seen = tuple[tuple[str, int, int], ...]
"""The path, size and modification time of each file of a skill."""

_read: dict[Path, tuple[Seen, dict[str, Any], str]] = {}
"""What was read of each skill folder, so that a rescan reads again only the skills that changed."""


def _seen(folder: Path) -> Seen:
    files: list[tuple[str, int, int]] = []
    for current, dirs, names in os.walk(folder, followlinks=False):
        dirs.sort()
        inside = Path(current).relative_to(folder).as_posix()
        prefix = "" if inside == "." else f"{inside}/"
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or is_denied(path):
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            if stat.st_size <= MAX_SKILL_FILE_BYTES:
                files.append((prefix + name, stat.st_size, stat.st_mtime_ns))
    return tuple(files)


def _contents(folder: Path) -> tuple[dict[str, Any], str]:
    """The front matter of a skill's SKILL.md and the hash of all its files."""
    seen = _seen(folder)
    known = _read.get(folder)
    if known is not None and known[0] == seen:
        return known[1], known[2]
    files: list[tuple[str, bytes]] = []
    for name, _, _ in seen:
        with contextlib.suppress(OSError):
            files.append((name, (folder / name).read_bytes()))
    text = dict(files).get("SKILL.md")
    if text is None:  # a link, or too large to be hashed
        text = (folder / "SKILL.md").read_bytes()
    front, _ = parse(text.decode("utf-8", errors="replace"))
    _read[folder] = (seen, front, skill_content_hash(files))
    return front, _read[folder][2]


def read_skill(
    folder: Path,
    agent: AgentId,
    profile_id: str,
    scope: SkillScope,
    project: Path | None = None,
    plugin: str | None = None,
    place: Path | None = None,
    unnamed: str | None = None,
) -> Skill | None:
    """The skill in `folder`, or None when it has no SKILL.md. Both agents call a plugin's `<plugin>:<name>`. One whose
    SKILL.md gives no name is called `unnamed`, or else what its folder is called."""
    if not (folder / "SKILL.md").is_file():
        return None
    try:
        front, content_hash = _contents(folder)
    except OSError:
        return None
    description = front.get("description")
    name = str(front.get("name") or unnamed or folder.name)
    return Skill(
        agent=agent,
        profile_id=profile_id,
        scope=scope,
        project=project,
        name=f"{plugin}:{name}" if plugin else name,
        description=" ".join(description.split()) if isinstance(description, str) else None,
        path=folder,
        content_hash=content_hash,
        frontmatter=front,
        plugin=plugin,
        place=place,
    )


def skills_in(
    base: Path, agent: AgentId, profile_id: str, scope: SkillScope, project: Path | None = None
) -> list[Skill]:
    """The skills directly under `base`. Folders without a SKILL.md, such as hidden system folders, are skipped."""
    if not base.is_dir():
        return []
    found = [read_skill(folder, agent, profile_id, scope, project) for folder in sorted(base.iterdir())]
    return [skill for skill in found if skill is not None]
