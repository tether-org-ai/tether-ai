"""Skills and MCP servers (SDD 10 and 11.3): matrices per place, one entry in detail, and the reveal of one secret."""

import json
import os
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from tether.api.deps import IndexDep, ServicesDep
from tether.api.errors import ApiError
from tether.domain.identity import AGENT_NAMES
from tether.index.matrix import Matrix, mcp_matrix, skills_matrix
from tether.infra.logs import get_logger
from tether.services.reveal import RevealError, RevealField, reveal

log = get_logger(__name__)
router = APIRouter(tags=["extensions"])
MAX_TREE_ENTRIES = 500
MAX_SKILL_MD_BYTES = 100_000


class ColumnOut(BaseModel):
    id: str
    label: str
    path: str
    """The folder (skills) or config file (MCP) this column stands for."""
    agents: list[str]
    agent_names: list[str]
    profile_ids: list[str]
    scope: str
    project: str | None


class CellOut(BaseModel):
    state: Literal["same", "differs", "absent"]
    key: str | None = None
    detail: dict[str, object] = Field(default_factory=dict)


class RowOut(BaseModel):
    name: str
    cells: dict[str, CellOut]
    """By column id. Every column has a cell, `absent` where the name is not there."""


class MatrixOut(BaseModel):
    columns: list[ColumnOut]
    rows: list[RowOut]


def matrix_out(matrix: Matrix, shown: Callable[[str], str] = str) -> MatrixOut:
    return MatrixOut(
        columns=[
            ColumnOut(
                id=c.id,
                label=c.label,
                path=shown(c.path),
                agents=list(c.agents),
                agent_names=[AGENT_NAMES.get(a, a) for a in c.agents],
                profile_ids=list(c.profile_ids),
                scope=c.scope,
                project=c.project,
            )
            for c in matrix.columns
        ],
        rows=[
            RowOut(
                name=r.name,
                cells={cid: CellOut(state=c.state, key=c.key, detail=c.detail) for cid, c in r.cells.items()},
            )
            for r in matrix.rows
        ],
    )


@router.get("/skills")
def skills(conn: IndexDep, services: ServicesDep) -> MatrixOut:
    return matrix_out(skills_matrix(conn), services.settings.shown)


class TreeEntry(BaseModel):
    path: str
    kind: Literal["file", "dir", "link"]
    size: int | None


class SkillDetail(BaseModel):
    key: str
    name: str
    description: str | None
    agent: str
    agent_name: str
    profile_id: str
    scope: str
    project: str | None
    path: str
    plugin: str | None
    """The plugin that brings the skill, which is then view-only."""
    content_hash: str
    exists: bool
    tree: list[TreeEntry]
    tree_truncated: bool
    skill_md: str | None
    """The text of SKILL.md (cut at 100 KB), or null when there is none."""


def skill_tree(root: Path) -> tuple[list[TreeEntry], bool]:
    """The files under a skill folder, without following any symbolic link out of it."""
    entries: list[TreeEntry] = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs.sort()
        base = Path(current)
        for name in sorted(dirs) + sorted(files):
            if len(entries) >= MAX_TREE_ENTRIES:
                return entries, True
            full = base / name
            rel = full.relative_to(root).as_posix()
            if full.is_symlink():
                entries.append(TreeEntry(path=rel, kind="link", size=None))
            elif full.is_dir():
                entries.append(TreeEntry(path=rel, kind="dir", size=None))
            else:
                entries.append(TreeEntry(path=rel, kind="file", size=full.stat().st_size))
    return entries, False


def skill_detail(conn: sqlite3.Connection, key: str, shown: Callable[[str], str] = str) -> SkillDetail | None:
    """One skill with its files and SKILL.md, for the API and `tether skills show`. None when there is no such key."""
    row = conn.execute("SELECT * FROM skills WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    root = Path(row["path"])
    exists = root.is_dir() and not root.is_symlink()
    tree, truncated = skill_tree(root) if exists else ([], False)
    text: str | None = None
    md = root / "SKILL.md"
    if exists and md.is_file() and not md.is_symlink():
        try:
            with md.open("rb") as handle:
                text = handle.read(MAX_SKILL_MD_BYTES).decode("utf-8", errors="replace")
        except OSError:
            text = None
    return SkillDetail(
        key=key,
        name=row["name"],
        description=row["description"],
        agent=row["agent"],
        agent_name=AGENT_NAMES.get(row["agent"], row["agent"]),
        profile_id=row["profile_id"],
        scope=row["scope"],
        project=row["project"],
        path=shown(row["path"]),
        plugin=row["plugin"],
        content_hash=row["content_hash"],
        exists=exists,
        tree=tree,
        tree_truncated=truncated,
        skill_md=text,
    )


@router.get("/skills/{key}")
def skill(key: str, conn: IndexDep, services: ServicesDep) -> SkillDetail:
    found = skill_detail(conn, key, services.settings.shown)
    if found is None:
        raise ApiError("NOT_FOUND", "There is no skill with this key.")
    return found


@router.get("/mcp")
def mcp(conn: IndexDep, services: ServicesDep) -> MatrixOut:
    return matrix_out(mcp_matrix(conn), services.settings.shown)


class McpDetail(BaseModel):
    key: str
    name: str
    agent: str
    agent_name: str
    profile_id: str
    scope: str
    project: str | None
    source: str
    plugin: str | None
    """The plugin that brings the server, which is then view-only: it can be copied, not changed."""
    transport: str
    enabled: bool
    command: str | None
    args: list[str]
    url: str | None
    env: dict[str, str]
    headers: dict[str, str]
    extra_keys: list[str]
    """Every secret above is masked. Use `POST /api/mcp/reveal` to read one."""


def mcp_detail(conn: sqlite3.Connection, key: str, shown: Callable[[str], str] = str) -> McpDetail | None:
    """One MCP server as stored in the index, every secret masked. None when there is no such key."""
    row = conn.execute("SELECT * FROM mcp_entries WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    spec = json.loads(row["spec_masked"])
    return McpDetail(
        key=key,
        name=row["name"],
        agent=row["agent"],
        agent_name=AGENT_NAMES.get(row["agent"], row["agent"]),
        profile_id=row["profile_id"],
        scope=row["scope"],
        project=row["project"],
        source=shown(row["source"]),
        plugin=row["plugin"],
        transport=row["transport"],
        enabled=bool(row["enabled"]),
        command=spec.get("command"),
        args=spec.get("args", []),
        url=spec.get("url"),
        env=spec.get("env", {}),
        headers=spec.get("headers", {}),
        extra_keys=spec.get("extra_keys", []),
    )


@router.get("/mcp/{key}")
def mcp_server(key: str, conn: IndexDep, services: ServicesDep) -> McpDetail:
    found = mcp_detail(conn, key, services.settings.shown)
    if found is None:
        raise ApiError("NOT_FOUND", "There is no MCP server with this key.")
    return found


class RevealRequest(BaseModel):
    key: str
    field: RevealField
    name: Annotated[str, Field(max_length=500)] = ""
    """The variable or header name; for `args`, the argument's position; ignored for `url`."""


class RevealResponse(BaseModel):
    value: str


@router.post("/mcp/reveal")
def reveal_secret(body: RevealRequest, conn: IndexDep, services: ServicesDep) -> RevealResponse:
    """The clear value of one secret. It is read from the agent's own file, never from the index, and only the fact
    that it was asked for is logged."""
    row = conn.execute("SELECT * FROM mcp_entries WHERE key = ?", (body.key,)).fetchone()
    if row is None:
        raise ApiError("NOT_FOUND", "There is no MCP server with this key.")
    try:
        value = reveal(services.registry, dict(row), body.field, body.name)
    except RevealError as exc:
        raise ApiError("NOT_FOUND", str(exc)) from None
    log.info("mcp_secret_revealed", server=row["name"], agent=row["agent"], field=body.field, name=body.name[:100])
    return RevealResponse(value=value)
