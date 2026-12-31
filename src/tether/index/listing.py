"""List sessions with filters, a sort and cursor paging (SDD 11.3, FR-SES-02).

Paging is by keyset, not by offset: a cursor remembers the sort value and key of the last row shown, so a page never
repeats or skips a session because the index changed between two requests (a new session at the top shifts nothing).
A cursor only works for the sort and direction it was made for.
"""

import base64
import json
import sqlite3
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any, Literal

from tether.domain.session import SessionMeta
from tether.index.account import ACCOUNT_FACETS, RESOLVED_PROFILE
from tether.index.query import Query
from tether.index.repo import TIME_FORMAT, Repo
from tether.index.search import session_filters

SortKey = Literal["updated", "created", "messages", "size", "title"]
SORT_EXPRESSIONS: dict[str, str] = {
    "updated": "s.updated_at",
    "created": "s.created_at",
    "messages": "s.message_count",
    "size": "s.size_bytes",
    "title": "lower(coalesce(s.title, ''))",
}
PAGE_SIZE = 100


class BadCursor(ValueError):
    """The cursor is not one this listing made, or belongs to another sort."""


@dataclass(frozen=True)
class Listed:
    """A session as the list shows it: its metadata plus what the screen needs from its profile."""

    meta: SessionMeta
    est_tokens: int | None
    preview: str | None
    account_email: str | None
    account_name: str | None
    shared_by: str | None = None
    shared_at: str | None = None
    """Who shared the session and when, when it was added from a package (FR-SHR-06)."""


@dataclass(frozen=True)
class ListPage:
    items: list[Listed]
    next_cursor: str | None
    total: int


def encode_cursor(sort: str, descending: bool, value: Any, key: str) -> str:
    raw = json.dumps([sort, descending, value, key], separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str, sort: str, descending: bool) -> tuple[Any, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        found_sort, found_descending, value, key = json.loads(base64.urlsafe_b64decode(padded))
    except (ValueError, TypeError) as exc:
        raise BadCursor("the cursor is not valid") from exc
    if (found_sort, found_descending) != (sort, descending) or not isinstance(key, str):
        raise BadCursor("the cursor belongs to another sort order")
    return value, key


def _day_start(day: date) -> str:
    return datetime.combine(day, datetime.min.time()).strftime(TIME_FORMAT)


def _like(value: str) -> str:
    return "%" + value.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


@dataclass(frozen=True)
class Filters:
    """What the session list is narrowed by: `query` holds the agents, accounts, projects and first day."""

    query: Query = field(default_factory=Query)
    models: tuple[str, ...] = ()
    before: date | None = None
    shared: bool = False


def _matching(filters: Filters, *, archived: bool = False) -> tuple[str, list[object]]:
    """SQL conditions over `sessions AS s` for the sessions `filters` leaves, with their parameters."""
    where, params = session_filters(filters.query)
    if filters.models:
        any_model = " OR ".join(
            "EXISTS (SELECT 1 FROM json_each(s.models) WHERE lower(value) LIKE ? ESCAPE '\\')" for _ in filters.models
        )
        where = f"{where} AND ({any_model})"
        params += [_like(m) for m in filters.models]
    if filters.before:
        where += " AND s.updated_at < ?"
        params.append(_day_start(filters.before + timedelta(days=1)))
    if filters.shared:
        where += " AND s.shared_by IS NOT NULL"
    if not archived:
        where += " AND s.archived = 0"
    return where, params


def list_sessions(
    conn: sqlite3.Connection,
    query: Query,
    *,
    models: tuple[str, ...] = (),
    before: date | None = None,
    shared: bool = False,
    archived: bool = False,
    sort: SortKey = "updated",
    descending: bool = True,
    cursor: str | None = None,
    limit: int = PAGE_SIZE,
) -> ListPage:
    """One page of sessions matching the filters of `query` (agents, accounts, projects, after) and the extra ones.
    Sessions archived in their agent are left out unless `archived` asks for them too."""
    where, params = _matching(Filters(query, models, before, shared), archived=archived)
    total = conn.execute(f"SELECT count(*) FROM sessions s WHERE {where}", params).fetchone()[0]  # noqa: S608 - fixed fragments

    expression = SORT_EXPRESSIONS[sort]
    direction = "DESC" if descending else "ASC"
    page_where, page_params = where, list(params)
    if cursor is not None:
        value, key = decode_cursor(cursor, sort, descending)
        page_where += f" AND ({expression}, s.key) {'<' if descending else '>'} (?, ?)"
        page_params += [value, key]
    rows = conn.execute(
        f"SELECT s.*, {expression} AS sort_value, p.email AS account_email, "  # noqa: S608 - `expression` comes from SORT_EXPRESSIONS
        "p.title AS account_name "
        f"FROM sessions s LEFT JOIN profiles p ON p.id = {RESOLVED_PROFILE} "
        f"WHERE {page_where} ORDER BY {expression} {direction}, s.key {direction} LIMIT ?",
        [*page_params, limit + 1],
    ).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    items = [
        Listed(
            meta=Repo._meta(row),
            est_tokens=row["est_tokens"],
            preview=row["preview"],
            account_email=row["account_email"],
            account_name=row["account_name"],
            shared_by=row["shared_by"],
            shared_at=row["shared_at"],
        )
        for row in rows
    ]
    next_cursor = encode_cursor(sort, descending, rows[-1]["sort_value"], rows[-1]["key"]) if more and rows else None
    return ListPage(items=items, next_cursor=next_cursor, total=total)


def active_sessions(conn: sqlite3.Connection) -> list[SessionMeta]:
    """Every session the list shows without filters: not the hidden ones, nor those archived in their agent."""
    where, params = _matching(Filters())
    rows = conn.execute(f"SELECT s.* FROM sessions s WHERE {where} ORDER BY s.key", params)  # noqa: S608 - fixed fragments
    return [Repo._meta(row) for row in rows]


@dataclass(frozen=True)
class Facet:
    """One value a filter can take, and how many sessions have it."""

    value: str
    count: int
    name: str | None = None
    """What to show instead of `value`, when `value` is an id nobody would recognise."""


@dataclass(frozen=True)
class Facets:
    agents: list[Facet]
    accounts: list[Facet]
    projects: list[Facet]
    models: list[Facet]
    newest: str | None
    """When the newest session was last active: a period that ends before it holds nothing."""
    shared: int
    """How many were added from a package."""


FACET_LIMIT = 50
"""The most values of one kind the filter panel offers: the commonest ones. The text filters reach the rest."""


def facets(conn: sqlite3.Connection, filters: Filters | None = None) -> Facets:
    """The values the list can be filtered by, with counts over the sessions the list shows (SDD 13.2's facet
    panel): not the hidden ones, and not those archived in their agent.

    Each filter is counted over the sessions the other filters leave, so it offers only what would find something. What
    is chosen in it does not narrow it, because several of its values can be chosen.

    An account is named the way its filter matches it: a Claude Desktop account and a Claude Code folder beside it by
    profile id, others by e-mail, else name, else profile id.
    """
    chosen = filters or Filters()
    query = chosen.query

    def counted(others: Filters, sql: str) -> list[Facet]:
        where, params = _matching(others)
        return [Facet(*row) for row in conn.execute(sql.format(where=where), (*params, FACET_LIMIT))]

    def single(others: Filters, value: str) -> Any:
        where, params = _matching(others)
        return conn.execute(f"SELECT {value} FROM sessions s WHERE {where}", params).fetchone()[0]  # noqa: S608 - fixed fragments

    return Facets(
        agents=counted(
            replace(chosen, query=replace(query, agents=())),
            "SELECT s.agent, count(*) AS n FROM sessions s WHERE {where} "
            "GROUP BY s.agent ORDER BY n DESC, s.agent LIMIT ?",
        ),
        accounts=counted(
            replace(chosen, query=replace(query, accounts=())),
            f"SELECT value, count(DISTINCT key) AS n, max(name) AS name FROM ({ACCOUNT_FACETS}) "  # noqa: S608 - fixed fragments
            "WHERE key IN (SELECT s.key FROM sessions s WHERE {where}) "
            "GROUP BY value ORDER BY n DESC, value LIMIT ?",
        ),
        projects=counted(
            replace(chosen, query=replace(query, projects=())),
            "SELECT s.cwd, count(*) AS n FROM sessions s WHERE {where} AND s.cwd IS NOT NULL AND s.cwd != '' "
            "GROUP BY s.cwd ORDER BY n DESC, s.cwd LIMIT ?",
        ),
        models=counted(
            replace(chosen, models=()),
            "SELECT m.value, count(*) AS n FROM sessions s, json_each(s.models) m WHERE {where} "
            "GROUP BY m.value ORDER BY n DESC, m.value LIMIT ?",
        ),
        newest=single(replace(chosen, query=replace(query, after=None), before=None), "max(s.updated_at)"),
        shared=single(replace(chosen, shared=True), "count(*)"),
    )


def _listed(row: sqlite3.Row) -> Listed:
    return Listed(
        meta=Repo._meta(row),
        est_tokens=row["est_tokens"],
        preview=row["preview"],
        account_email=row["account_email"],
        account_name=row["account_name"],
        shared_by=row["shared_by"],
        shared_at=row["shared_at"],
    )


def get_many(conn: sqlite3.Connection, keys: list[str]) -> dict[str, Listed]:
    """The visible sessions among `keys`, with their profile details, in the order given."""
    found: dict[str, Listed] = {}
    for start in range(0, len(keys), 500):
        chunk = keys[start : start + 500]
        marks = ",".join("?" * len(chunk))
        rows = conn.execute(
            "SELECT s.*, p.email AS account_email, p.title AS account_name "  # noqa: S608 - placeholders only
            f"FROM sessions s LEFT JOIN profiles p ON p.id = {RESOLVED_PROFILE} "
            f"WHERE s.hidden = 0 AND s.key IN ({marks})",
            chunk,
        )
        found.update({row["key"]: _listed(row) for row in rows})
    return {key: found[key] for key in keys if key in found}


def get_listed(conn: sqlite3.Connection, key: str) -> Listed | None:
    key = Repo(conn).current_key(key)
    return get_many(conn, [key]).get(key)
