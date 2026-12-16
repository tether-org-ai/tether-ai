"""Skills and MCP servers as matrices (SDD 10.1 and 10.2, FR-SKL-02, FR-MCP-02).

Rows are names. Columns are the places a name can live: for skills the folder that holds the skill folders, for MCP
servers the configuration file (plus the project, for project and local scope). Agents that read the same place share
a column, so "Cursor + Cursor CLI" is one column and a change to it is one change. A cell says whether the entry is
`same` as most of its row, `differs`, or is `absent` from that place.
"""

import hashlib
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Literal

from tether.domain.identity import AGENT_NAMES

CellState = Literal["same", "differs", "absent"]


@dataclass(frozen=True)
class Column:
    id: str
    label: str
    path: str
    agents: tuple[str, ...]
    profile_ids: tuple[str, ...]
    scope: str
    project: str | None


@dataclass(frozen=True)
class Cell:
    state: CellState
    key: str | None = None
    digest: str | None = None
    detail: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Row:
    name: str
    cells: dict[str, Cell]


@dataclass(frozen=True)
class Matrix:
    columns: list[Column]
    rows: list[Row]


def column_id(*parts: object) -> str:
    return hashlib.sha256("\0".join(str(p) for p in parts).encode()).hexdigest()[:10]


def _label(agents: tuple[str, ...], scope: str, project: str | None) -> str:
    names = " + ".join(AGENT_NAMES.get(a, a) for a in agents)
    where = f"{scope} · {PurePath(project).name}" if project else scope
    return f"{names} · {where}"


def _majority(values: list[str]) -> str:
    """The most common value; on a tie the smallest, so the answer never depends on row order."""
    counts = Counter(values)
    top = max(counts.values())
    return min(v for v, n in counts.items() if n == top)


def _build(entries: list[dict[str, object]], where: dict[str, tuple[str, str, str | None]]) -> Matrix:
    """`entries` have name, column, key, digest, agent, profile_id and detail; `where` maps a column id to its path,
    scope and project."""
    members: dict[str, list[dict[str, object]]] = {}
    for entry in entries:
        members.setdefault(str(entry["column"]), []).append(entry)
    columns = []
    for column_key, found in sorted(members.items(), key=lambda kv: (where[kv[0]][0], kv[0])):
        path, scope, project = where[column_key]
        agents = tuple(sorted({str(e["agent"]) for e in found}))
        profiles = tuple(sorted({str(e["profile_id"]) for e in found}))
        columns.append(Column(column_key, _label(agents, scope, project), path, agents, profiles, scope, project))
    by_name: dict[str, dict[str, dict[str, object]]] = {}
    for entry in entries:
        by_name.setdefault(str(entry["name"]), {})[str(entry["column"])] = entry
    rows = []
    for name in sorted(by_name, key=str.lower):
        present = by_name[name]
        common = _majority([str(e["digest"]) for e in present.values()])
        cells: dict[str, Cell] = {}
        for place in columns:
            here = present.get(place.id)
            if here is None:
                cells[place.id] = Cell("absent")
            else:
                state: CellState = "same" if here["digest"] == common else "differs"
                detail = here["detail"]
                cells[place.id] = Cell(
                    state, str(here["key"]), str(here["digest"]), detail if isinstance(detail, dict) else {}
                )
        rows.append(Row(name, cells))
    return Matrix(columns, rows)


def skills_matrix(conn: sqlite3.Connection) -> Matrix:
    entries: list[dict[str, object]] = []
    where: dict[str, tuple[str, str, str | None]] = {}
    for row in conn.execute("SELECT * FROM skills"):
        folder = str(PurePath(row["path"]).parent)
        column = column_id(folder, row["scope"], row["project"])
        where[column] = (folder, row["scope"], row["project"])
        entries.append(
            {
                "name": row["name"],
                "column": column,
                "key": row["key"],
                "digest": row["content_hash"],
                "agent": row["agent"],
                "profile_id": row["profile_id"],
                "detail": {"description": row["description"]},
            }
        )
    return _build(entries, where)


def mcp_matrix(conn: sqlite3.Connection) -> Matrix:
    entries: list[dict[str, object]] = []
    where: dict[str, tuple[str, str, str | None]] = {}
    for row in conn.execute("SELECT * FROM mcp_entries"):
        column = column_id(row["source"], row["scope"], row["project"])
        where[column] = (row["source"], row["scope"], row["project"])
        entries.append(
            {
                "name": row["name"],
                "column": column,
                "key": row["key"],
                "digest": row["spec_hash"],
                "agent": row["agent"],
                "profile_id": row["profile_id"],
                "detail": {"transport": row["transport"], "enabled": bool(row["enabled"])},
            }
        )
    return _build(entries, where)
