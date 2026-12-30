"""Plans that change skills (SDD 8, FR-SKL-04 to 06): copy to other agents, real copy or symlink, and delete.

A skill is a folder. A copy puts the folder where the target agent looks for skills; a link points there instead, so
later edits of the original show up. Before copying, front-matter the target does not read is named in the plan."""

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

from tether.adapters.base import SkillWriter
from tether.domain.identity import AGENT_NAMES, Profile
from tether.domain.operations import FileAction, GuardSpec, PreviewItem, VerifySpec, WritePlan
from tether.engine.guards import PlanRefused
from tether.infra.fingerprint import state_of

if TYPE_CHECKING:
    from tether.services.writes import PlanBuilder, WriteContext

FOLDER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class _Skill:
    def __init__(self, row: Any) -> None:
        self.key: str = row["key"]
        self.agent: str = row["agent"]
        self.profile_id: str = row["profile_id"]
        self.scope: Literal["global", "project"] = row["scope"]
        self.project: Path | None = Path(row["project"]) if row["project"] else None
        self.name: str = row["name"]
        self.path = Path(row["path"])
        self.content_hash: str = row["content_hash"]


def _skills(context: "WriteContext", params: dict[str, Any]) -> list[_Skill]:
    keys = params.get("keys")
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k for k in keys):
        raise PlanRefused("INVALID_REQUEST", 'Say which skills: {"keys": [<key>, ...]}.')
    found: list[_Skill] = []
    with context.services.index() as conn:
        for key in dict.fromkeys(keys):
            row = conn.execute("SELECT * FROM skills WHERE key = ?", (key,)).fetchone()
            if row is None:
                raise PlanRefused("NOT_FOUND", "There is no skill with this key.")
            if row["scope"] in {"plugin", "system"}:
                agent = AGENT_NAMES.get(row["agent"], row["agent"])
                whose = f"comes from the {row['plugin']} plugin" if row["plugin"] else f"is built into {agent}"
                raise PlanRefused("UNSUPPORTED", f"“{row['name']}” {whose}, so it can only be viewed here.")
            found.append(_Skill(row))
    return found


def _writer(context: "WriteContext", agent: str) -> SkillWriter:
    adapter = context.adapter(agent)
    if not context.can(agent, "skills.write"):
        raise PlanRefused("UNSUPPORTED", f"{AGENT_NAMES.get(agent, agent)} skills cannot be changed yet.")
    return cast(SkillWriter, adapter)


def assemble(
    kind: str,
    title: str,
    context: "WriteContext",
    actions: list[FileAction],
    preview: list[PreviewItem],
    profiles: list[Profile],
    warnings: list[str],
    projects: list[Path],
) -> WritePlan:
    guards = [GuardSpec(agent=p.agent, profile_id=p.id) for p in dict.fromkeys(profiles)]
    return WritePlan.model_validate(
        {
            "id": "",
            "kind": kind,
            "title": title,
            "actions": actions,
            "guards": guards,
            "verify": VerifySpec(configs=guards),
            "preview": preview,
            "warnings": warnings,
            "projects": sorted(set(projects)),
            "created_at": context.services.writes.clock(),
        }
    )


def plan_delete(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """Take skill folders away. A skill that is a link is only unlinked (FR-SKL-06)."""
    skills = _skills(context, params)
    actions: list[FileAction] = []
    preview: list[PreviewItem] = []
    profiles: list[Profile] = []
    warnings: list[str] = []
    for skill in {s.path: s for s in skills}.values():  # one folder may be listed by two agents
        profile = context.profile(skill.profile_id)
        if others := _also_read_by(context, skill):
            warnings.append(f"{' and '.join(others)} read “{skill.name}” from the same folder, so it goes there too.")
            profiles += others.values()
        actions.append(FileAction(kind="delete", path=skill.path, expected_hash=state_of(skill.path)))
        where = AGENT_NAMES.get(skill.agent, skill.agent)
        link = " It is a link; only the link goes." if skill.path.is_symlink() else ""
        preview.append(
            PreviewItem(
                path=skill.path,
                change="delete",
                summary=f"Delete the skill “{skill.name}” from {where}. It is kept in the trash.{link}",
            )
        )
        profiles.append(profile)
    names = ", ".join(sorted({s.name for s in skills}))
    projects = [s.project for s in skills if s.project is not None]
    return assemble("skill_delete", f"Delete {names}", context, actions, preview, profiles, warnings, projects)


def _also_read_by(context: "WriteContext", skill: _Skill) -> dict[str, Profile]:
    """The other agents that list this very folder, by name: OpenCode also reads Claude Code's skills."""
    with context.services.index() as conn:
        found = conn.execute(
            "SELECT agent, profile_id FROM skills WHERE path = ? AND agent <> ? ORDER BY agent",
            (str(skill.path), skill.agent),
        ).fetchall()
    return {AGENT_NAMES.get(row["agent"], row["agent"]): context.profile(row["profile_id"]) for row in found}


def _targets(
    context: "WriteContext", params: dict[str, Any]
) -> list[tuple[Profile, Literal["global", "project"], Path | None]]:
    raw = params.get("targets")
    if not isinstance(raw, list) or not raw:
        raise PlanRefused("INVALID_REQUEST", 'Say where to copy to: {"targets": [{"profile_id": ..., "scope": ...}]}.')
    found: list[tuple[Profile, Literal["global", "project"], Path | None]] = []
    for item in raw:
        if not isinstance(item, dict) or item.get("scope", "global") not in {"global", "project"}:
            raise PlanRefused("INVALID_REQUEST", "Each target has a profile_id and a scope: global or project.")
        scope = cast(Literal["global", "project"], item.get("scope", "global"))
        project = Path(item["project"]) if item.get("project") else None
        if scope == "project" and (project is None or not project.is_absolute()):
            raise PlanRefused("INVALID_REQUEST", "A project target needs the project's folder.")
        found.append((context.profile(str(item.get("profile_id"))), scope, project))
    return found


def unread_fields(folder: Path, target: SkillWriter) -> list[str]:
    """The front-matter fields of the skill in `folder` that the target does not read."""
    from tether.adapters.sdk.frontmatter import parse

    try:
        front, _ = parse((folder / "SKILL.md").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []
    return sorted(str(k) for k in front if str(k) not in target.skill_fields)


def plan_copy(context: "WriteContext", params: dict[str, Any]) -> WritePlan:
    """Copy skills to other agents or scopes, as a real copy or a symlink (FR-SKL-04), naming the front-matter fields
    the target does not read (FR-SKL-05)."""
    mode = params.get("mode", "copy")
    if mode not in {"copy", "symlink"}:
        raise PlanRefused("INVALID_REQUEST", '`mode` is "copy" or "symlink".')
    overwrite = params.get("overwrite") is True
    skills = _skills(context, params)
    actions: list[FileAction] = []
    preview: list[PreviewItem] = []
    profiles: list[Profile] = []
    warnings: list[str] = []
    projects: list[Path] = []
    for profile, scope, project in _targets(context, params):
        writer = _writer(context, profile.agent)
        base = writer.skills_dir(profile, scope, project)
        where = AGENT_NAMES.get(profile.agent, profile.agent)
        if base is None:
            warnings.append(f"{where} has no {scope} skills folder here, so nothing was copied to it.")
            continue
        for skill in skills:
            folder = skill.path.name
            if not FOLDER.match(folder):
                warnings.append(f"“{skill.name}” has a folder name {where} would not accept, so it was not copied.")
                continue
            destination = base / folder
            if destination.resolve() == skill.path.resolve():
                warnings.append(f"“{skill.name}” is already in that folder.")
                continue
            present = state_of(destination)
            if destination.exists() or destination.is_symlink():
                same = destination.is_dir() and state_of(destination) == state_of(skill.path)
                if same:
                    warnings.append(f"“{skill.name}” is already in {where}, the same.")
                    continue
                if not overwrite:
                    warnings.append(f"“{skill.name}” is already in {where} with other content (use overwrite).")
                    continue
                actions.append(FileAction(kind="delete", path=destination, expected_hash=present))
            for field in unread_fields(skill.path, writer):
                warnings.append(f"“{skill.name}”: {where} does not read `{field}`.")
            kind: Literal["copytree", "symlink"] = "symlink" if mode == "symlink" else "copytree"
            actions.append(FileAction(kind=kind, path=destination, target=skill.path))
            how = "A link to the original" if mode == "symlink" else "A copy"
            preview.append(
                PreviewItem(path=destination, change="create", summary=f"{how} of the skill “{skill.name}” in {where}")
            )
            profiles.append(profile)
            if project is not None:
                projects.append(project)
    if not preview:
        raise PlanRefused("UNSUPPORTED", " ".join(warnings) or "Nothing could be copied.")
    names = ", ".join(sorted({s.name for s in skills}))
    return assemble("skill_copy", f"Copy {names}", context, actions, preview, profiles, warnings, projects)


def register(builders: "dict[str, PlanBuilder]") -> None:
    builders.update({"skill_delete": plan_delete, "skill_copy": plan_copy})
