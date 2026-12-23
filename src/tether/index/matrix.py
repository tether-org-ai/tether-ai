"""Skills and MCP servers as matrices (SDD 10.1 and 10.2, FR-SKL-02, FR-MCP-02).

Rows are names. Columns are the places a name can live: for skills the folder that holds the skill folders, for MCP
servers the configuration file (plus the project, for project and local scope); for both also the folder of a group of
plugins: the installed ones, or those of one claude.ai account. Agents that read the same place share a column, so
"Cursor + Cursor CLI" is one column and a change to it is one change. A cell says whether the entry is `same` as most
of its row, `differs`, or is `absent` from that place.
"""

import hashlib
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Literal

from tether.domain.identity import AGENT_NAMES

CellState = Literal["same", "differs", "absent"]
SCOPE_NAMES = {"plugin": "plugins", "system": "built in"}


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


def _label(agents: tuple[str, ...], scope: str, project: str | None, account: str | None = None) -> str:
    names = " + ".join(AGENT_NAMES.get(a, a) for a in agents)
    parts = [names, SCOPE_NAMES.get(scope, scope), account, PurePath(project).name if project else None]
    return " · ".join(part for part in parts if part)


def _majority(values: list[str]) -> str:
    """The most common value; on a tie the smallest, so the answer never depends on row order."""
    counts = Counter(values)
    top = max(counts.values())
    return min(v for v, n in counts.items() if n == top)


def _build(
    entries: list[dict[str, object]],
    where: dict[str, tuple[str, str, str | None]],
    accounts: dict[str, str] | None = None,
) -> Matrix:
    """`entries` have name, column, key, digest, agent, profile_id and detail; `where` maps a column id to its path,
    scope and project; `accounts` has the title of each account whose plugins have a column of their own."""
    members: dict[str, list[dict[str, object]]] = {}
    for entry in entries:
        members.setdefault(str(entry["column"]), []).append(entry)
    columns = []
    for column_key, found in sorted(members.items(), key=lambda kv: (where[kv[0]][0], kv[0])):
        path, scope, project = where[column_key]
        agents = tuple(sorted({str(e["agent"]) for e in found}))
        profiles = tuple(sorted({str(e["profile_id"]) for e in found}))
        label = _label(agents, scope, project, (accounts or {}).get(column_key))
        columns.append(Column(column_key, label, path, agents, profiles, scope, project))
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
    accounts: dict[str, str] = {}
    for row in conn.execute(
        "SELECT s.*, p.kind AS profile_kind, p.title AS profile_title "
        "FROM skills s LEFT JOIN profiles p ON p.id = s.profile_id"
    ):
        folder = row["place"] or str(PurePath(row["path"]).parent)
        column = column_id(folder, row["scope"], row["project"])
        where[column] = (folder, row["scope"], row["project"])
        if row["scope"] == "plugin" and row["profile_kind"] == "desktop-account":
            accounts[column] = row["profile_title"]
        entries.append(
            {
                "name": row["name"],
                "column": column,
                "key": row["key"],
                "digest": row["content_hash"],
                "agent": row["agent"],
                "profile_id": row["profile_id"],
                "detail": {
                    "description": row["description"],
                    **({"plugin": row["plugin"]} if row["plugin"] else {}),
                },
            }
        )
    return _build(entries, where, accounts)


def mcp_matrix(conn: sqlite3.Connection) -> Matrix:
    entries: list[dict[str, object]] = []
    where: dict[str, tuple[str, str, str | None]] = {}
    accounts: dict[str, str] = {}
    for row in conn.execute(
        "SELECT m.*, p.kind AS profile_kind, p.title AS profile_title "
        "FROM mcp_entries m LEFT JOIN profiles p ON p.id = m.profile_id"
    ):
        place = row["place"] or row["source"]
        column = column_id(place, row["scope"], row["project"])
        where[column] = (place, row["scope"], row["project"])
        if row["scope"] == "plugin" and row["profile_kind"] == "desktop-account":
            accounts[column] = row["profile_title"]
        entries.append(
            {
                "name": row["name"],
                "column": column,
                "key": row["key"],
                "digest": row["spec_hash"],
                "agent": row["agent"],
                "profile_id": row["profile_id"],
                "detail": {
                    "transport": row["transport"],
                    "enabled": bool(row["enabled"]),
                    **({"plugin": row["plugin"]} if row["plugin"] else {}),
                },
            }
        )
    return _build(entries, where, accounts)
