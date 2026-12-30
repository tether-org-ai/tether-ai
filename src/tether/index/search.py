"""Run a search over index.db (SDD 7.4).

Filters become SQL conditions on `sessions`. Words and phrases become one quoted FTS5 MATCH. Hits are ranked by
bm25, grouped by session (best three per session), and shown with a 12-token snippet. Sessions are ordered by their
best hit. Markers around the matched words in a snippet are control characters, never HTML: the text of a message can
contain anything, so the screen decides how to draw a match.
"""

import re
import sqlite3
import threading
from collections import Counter, OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import PurePosixPath

from tether.domain.session import SessionMeta
from tether.index.account import HELD_BY, RESOLVED_PROFILE
from tether.index.query import Query, match_expression
from tether.index.repo import TIME_FORMAT, Repo

HITS_PER_SESSION = 3
SNIPPET_TOKENS = 12
MAX_TEXT_HITS = 3000
"""Most text hits read per search. The best of them are grouped, so a very common word costs a bounded amount."""
MARK_ON, MARK_OFF = "\x02", "\x03"
_MARKS = re.compile(f"([{MARK_ON}{MARK_OFF}])")


@dataclass(frozen=True)
class Segment:
    text: str
    match: bool = False


def segments(snippet: str) -> list[Segment]:
    """Split a snippet at the match markers into plain and matched pieces."""
    out: list[Segment] = []
    on = False
    for piece in _MARKS.split(snippet):
        if piece == MARK_ON:
            on = True
        elif piece == MARK_OFF:
            on = False
        elif piece:
            out.append(Segment(piece, on))
    return out


@dataclass(frozen=True)
class Hit:
    message_id: str
    role: str
    timestamp: str
    snippet: list[Segment]
    score: float
    rowid: int = 0
    """The message's row in the full-text table, to cut its snippet once the page it is on is known."""


@dataclass
class SessionResult:
    key: str
    updated_at: str
    """When the session was last active, as stored: it sorts like the time it writes."""
    session: SessionMeta = field(init=False, repr=False)
    """The session's details. Only the results of the page `Search.run` returns have them: loading them for every
    match would cost more than finding the matches."""
    hits: list[Hit] = field(default_factory=list)
    title_match: bool = False
    score: float = 0.0
    matches: int = 0
    """How many of its messages match: the hits are only the best few of them."""


@dataclass(frozen=True)
class FacetCount:
    value: str
    count: int


_WIDE_KEEP = 16
_wide_cache: OrderedDict[tuple[object, ...], list["_Found"]] = OrderedDict()
_wide_lock = threading.Lock()

FACET_LIMIT = 10
"""Most choices offered for one facet, the biggest first."""


@dataclass
class SearchPage:
    total: int
    results: list[SessionResult]
    problems: tuple[str, ...] = ()
    matches: int = 0
    """The matching messages in all the sessions found, not only the ones on this page."""
    agents: list[FacetCount] = field(default_factory=list)
    projects: list[FacetCount] = field(default_factory=list)
    """What the results hold, to narrow them by. Each is counted with every filter but its own, so choosing one
    leaves the others on offer."""


@dataclass(frozen=True)
class _Found:
    """A session a query finds, with what facets and counts need and none of what a listing needs."""

    key: str
    agent: str
    cwd: str | None
    matches: int
    """The messages of the session that match: 0 when it was found by its title, its folder or the filters alone."""
    updated_at: str


def _facet(found: list[_Found], value_of: Callable[[_Found], str | None]) -> list[FacetCount]:
    """The matches of each value, the biggest first. A session found without a matching message counts once."""
    counts: Counter[str] = Counter()
    for item in found:
        value = value_of(item)
        if value:
            counts[value] += max(item.matches, 1)
    ranked = sorted(counts.items(), key=lambda entry: (-entry[1], entry[0]))
    return [FacetCount(value, count) for value, count in ranked[:FACET_LIMIT]]


def _project_facet(found: list[_Found]) -> list[FacetCount]:
    """The folders on offer, each counted by the rule `project:` filters with (a piece of the path, in any case), so a
    choice's count is what choosing it returns."""
    counts = []
    for folder in _facet(found, _folder):
        piece = folder.value.lower()
        counts.append(
            FacetCount(
                folder.value,
                sum(max(i.matches, 1) for i in found if i.cwd is not None and piece in i.cwd.lower()),
            )
        )
    return sorted(counts, key=lambda f: (-f.count, f.value))


def _in_agents(item: _Found, agents: tuple[str, ...]) -> bool:
    return not agents or item.agent in agents


def _in_projects(item: _Found, projects: tuple[str, ...]) -> bool:
    """The same test as the SQL filter: a project is a piece of the folder's path, in any case."""
    return not projects or (item.cwd is not None and any(p.lower() in item.cwd.lower() for p in projects))


def _folder(item: _Found) -> str | None:
    return PurePosixPath(item.cwd).name if item.cwd else None


def _like(value: str) -> str:
    """A LIKE pattern matching `value` anywhere, with its own `%` and `_` taken literally (use ESCAPE '\\')."""
    return "%" + value.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _title_conditions(query: Query) -> tuple[str, list[str]]:
    """The SQL that is true of a session whose title or folder contains every term, and its parameters."""
    conditions = " AND ".join(
        "(lower(coalesce(s.title, '')) LIKE ? ESCAPE '\\' OR lower(coalesce(s.cwd, '')) LIKE ? ESCAPE '\\')"
        for _ in query.terms
    )
    return conditions, [_like(term.text) for term in query.terms for _ in range(2)]


def session_filters(query: Query) -> tuple[str, list[object]]:
    """SQL conditions (joined by AND) over `sessions AS s`, with their parameters."""
    where = ["s.hidden = 0"]
    params: list[object] = []
    if query.agents:
        where.append(f"s.agent IN ({','.join('?' * len(query.agents))})")
        params += query.agents
    if query.projects:
        where.append("(" + " OR ".join("lower(s.cwd) LIKE ? ESCAPE '\\'" for _ in query.projects) + ")")
        params += [_like(p) for p in query.projects]
    if query.accounts:
        # A session belongs to the account it shows (see tether.index.account): the filter matches that profile's
        # e-mail, name or title (`Account1`), or the account id itself. A profile id is exact: what that profile holds.
        match = (
            "lower(coalesce(ap.email, '')) LIKE ? ESCAPE '\\' "
            "OR lower(coalesce(ap.display_name, '')) LIKE ? ESCAPE '\\' "
            "OR lower(ap.title) LIKE ? ESCAPE '\\' OR ap.account_uuid = ?"
        )
        per = []
        for account in query.accounts:
            # The names are read once per search, not once per message: the inner query does not look at `s`.
            matching = f"SELECT ap.id FROM profiles ap WHERE {match}"  # noqa: S608 - fixed fragments; input reaches only the `?` parameters
            named = f"{RESOLVED_PROFILE} IN ({matching})"
            shared = f"EXISTS (SELECT 1 FROM json_each(s.history_profiles) h WHERE h.value IN ({matching}))"  # noqa: S608 - fixed
            per.append(f"{named} OR {shared} OR {HELD_BY}")
            like = _like(account)
            params += [like, like, like, account] * 2 + [account, account]
        where.append("(" + " OR ".join(per) + ")")
    if query.after:
        where.append("s.updated_at >= ?")
        params.append(datetime.combine(query.after, datetime.min.time()).strftime(TIME_FORMAT))
    return " AND ".join(where), params


class Search:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.repo = Repo(conn)

    def run(self, query: Query, *, limit: int = 50, offset: int = 0) -> SearchPage:
        ordered = self._ordered(query)
        # One scan finds every session with its message count; the agent and project filters are then applied to it
        # here, so the facets (each counted without its own filter) cost no second scan.
        wide = self._wide(replace(query, agents=(), projects=()))
        in_agents = [i for i in wide if _in_agents(i, query.agents)] if query.agents else wide
        in_projects = [i for i in wide if _in_projects(i, query.projects)] if query.projects else wide
        found = [i for i in in_agents if _in_projects(i, query.projects)] if query.projects else in_agents
        ordered = self._with_sessions_past_the_cap(ordered, found)
        page = self._attach(ordered[offset : offset + limit])
        self._cut_snippets(query, page)
        counts = {item.key: item.matches for item in found}
        for result in page:
            result.matches = counts.get(result.key, 0)
        by_agent, by_project = in_projects, in_agents
        return SearchPage(
            total=len(ordered),
            results=page,
            problems=query.problems,
            matches=sum(item.matches for item in found),
            agents=_facet(by_agent, lambda item: item.agent),
            projects=_project_facet(by_project),
        )

    def _wide(self, query: Query) -> list[_Found]:
        """`_found` for a query without its agent and project filters. Choosing an agent or a project, paging and
        searching the same words again all ask for the same scan, so the last few are kept, for as long as the index
        stays as it was (the newest `indexed_at` and the number of sessions say that)."""
        if not query.has_text:
            return self._found(query)
        file = self.conn.execute("PRAGMA database_list").fetchone()["file"]
        stamp = tuple(self.conn.execute("SELECT max(indexed_at), count(*) FROM sessions").fetchone())
        key = (file, stamp, query.terms, query.roles, query.accounts, query.after)
        with _wide_lock:
            if key in _wide_cache:
                _wide_cache.move_to_end(key)
                return _wide_cache[key]
        found = self._found(query)
        with _wide_lock:
            _wide_cache[key] = found
            while len(_wide_cache) > _WIDE_KEEP:
                _wide_cache.popitem(last=False)
        return found

    @staticmethod
    def _with_sessions_past_the_cap(ordered: list[SessionResult], found: list[_Found]) -> list[SessionResult]:
        """The ranked sessions, then any other session that matches (its hits fell outside the best `MAX_TEXT_HITS`),
        the one with most matching messages first. Without this a very common word would count sessions the list
        never shows."""
        have = {result.key for result in ordered}
        rest = [item for item in found if item.key not in have]
        rest.sort(key=lambda item: item.updated_at, reverse=True)
        rest.sort(key=lambda item: item.matches, reverse=True)
        return ordered + [SessionResult(key=item.key, updated_at=item.updated_at) for item in rest]

    def _cut_snippets(self, query: Query, page: list[SessionResult]) -> None:
        """Give the hits of these sessions their snippets, with the matched words marked."""
        rowids = [hit.rowid for result in page for hit in result.hits]
        snippets: dict[int, list[Segment]] = {}
        for start in range(0, len(rowids), 500):
            chunk = rowids[start : start + 500]
            sql = (
                f"SELECT rowid, snippet(messages_fts, 0, '{MARK_ON}', '{MARK_OFF}', '…', {SNIPPET_TOKENS}) AS snip "  # noqa: S608 - fixed fragments only
                f"FROM messages_fts WHERE messages_fts MATCH ? AND rowid IN ({','.join('?' * len(chunk))})"
            )
            for row in self.conn.execute(sql, [match_expression(query.terms), *chunk]):
                snippets[row["rowid"]] = segments(row["snip"])
        for result in page:
            result.hits = [replace(hit, snippet=snippets.get(hit.rowid, [])) for hit in result.hits]

    def _found(self, query: Query) -> list[_Found]:
        """The sessions the query finds, each with how many of its messages match, counted in the database: no
        snippets, no ranking, no session details."""
        where, params = session_filters(query)
        if not query.has_text:
            rows = self.conn.execute(
                f"SELECT s.key, s.agent, s.cwd, s.updated_at FROM sessions s WHERE {where}",  # noqa: S608 - fixed fragments
                params,
            )
            return [_Found(r["key"], r["agent"], r["cwd"], 0, r["updated_at"]) for r in rows]
        role_where = f" AND f.role IN ({','.join('?' * len(query.roles))})" if query.roles else ""
        # Count the matches per session first, then look up the few thousand sessions: cheaper than joining every match.
        sql = (
            "SELECT g.key, s.agent, s.cwd, s.updated_at, g.n FROM ("  # noqa: S608 - fixed fragments only
            "SELECT f.session_key AS key, COUNT(*) AS n FROM messages_fts f "
            f"WHERE messages_fts MATCH ?{role_where} GROUP BY f.session_key"
            f") g JOIN sessions s ON s.key = g.key WHERE {where}"
        )
        found = {
            r["key"]: _Found(r["key"], r["agent"], r["cwd"], r["n"], r["updated_at"])
            for r in self.conn.execute(sql, [match_expression(query.terms), *query.roles, *params])
        }
        conditions, like = _title_conditions(query)
        titled = self.conn.execute(
            f"SELECT s.key, s.agent, s.cwd, s.updated_at FROM sessions s WHERE {where} AND {conditions}",  # noqa: S608 - fixed fragments
            [*params, *like],
        )
        for r in titled:
            found.setdefault(r["key"], _Found(r["key"], r["agent"], r["cwd"], 0, r["updated_at"]))
        return list(found.values())

    def _ordered(self, query: Query) -> list[SessionResult]:
        where, params = session_filters(query)
        if query.has_text:
            return self._with_title_matches(query, where, params, self._text_results(query, where, params))
        return self._filtered_sessions(where, params)

    # --- no words: the filters alone ------------------------------------------------------------

    def _filtered_sessions(self, where: str, params: list[object]) -> list[SessionResult]:
        rows = self.conn.execute(
            f"SELECT s.key, s.updated_at FROM sessions s WHERE {where} ORDER BY s.updated_at DESC",  # noqa: S608 - `where` is built from fixed fragments
            params,
        )
        return [SessionResult(key=r["key"], updated_at=r["updated_at"]) for r in rows]

    # --- words and phrases ----------------------------------------------------------------------

    def _text_results(self, query: Query, where: str, params: list[object]) -> list[SessionResult]:
        # `role:` narrows which messages match; it is a condition on the message, not on the session.
        role_where = f" AND f.role IN ({','.join('?' * len(query.roles))})" if query.roles else ""
        # Snippets are cut later, for the sessions of the page only: cutting 3,000 of them costs more than the search.
        sql = (
            "SELECT f.rowid AS rid, f.session_key AS key, s.updated_at AS updated, f.message_id, f.role, f.ts, "  # noqa: S608 - fixed fragments only
            "bm25(messages_fts) AS score "
            "FROM messages_fts f JOIN sessions s ON s.key = f.session_key "
            f"WHERE messages_fts MATCH ? AND {where}{role_where} ORDER BY score LIMIT {MAX_TEXT_HITS}"
        )
        by_session: dict[str, list[Hit]] = {}
        updated: dict[str, str] = {}
        for row in self.conn.execute(sql, [match_expression(query.terms), *params, *query.roles]):
            hits = by_session.setdefault(row["key"], [])
            updated[row["key"]] = row["updated"]
            if len(hits) < HITS_PER_SESSION:
                hits.append(Hit(row["message_id"], row["role"], row["ts"], [], row["score"], row["rid"]))
        results = [
            SessionResult(key=key, updated_at=updated[key], hits=hits, score=hits[0].score)
            for key, hits in by_session.items()
        ]
        # bm25 is lower for better matches; ties go to the more recently active session. (Two stable sorts: the
        # second one keeps the order of the first among equal scores.)
        results.sort(key=lambda r: r.updated_at, reverse=True)
        results.sort(key=lambda r: r.score)
        return results

    # --- title and path --------------------------------------------------------------------------

    def _with_title_matches(
        self, query: Query, where: str, params: list[object], text: list[SessionResult]
    ) -> list[SessionResult]:
        """Sessions whose title or folder contains every term go first, newest first, then the text hits by rank.
        A session found both ways appears once, at the top, with its text hits attached."""
        conditions, like = _title_conditions(query)
        rows = self.conn.execute(
            f"SELECT s.key, s.updated_at FROM sessions s WHERE {where} AND {conditions} ORDER BY s.updated_at DESC",  # noqa: S608 - fixed fragments
            [*params, *like],
        ).fetchall()
        if not rows:
            return text
        found = {r.key: r for r in text}
        first: list[SessionResult] = []
        for row in rows:
            result = found.get(row["key"]) or SessionResult(key=row["key"], updated_at=row["updated_at"])
            result.title_match = True
            first.append(result)
        taken = {row["key"] for row in rows}
        return first + [r for r in text if r.key not in taken]

    # --- helpers --------------------------------------------------------------------------------

    def _attach(self, page: list[SessionResult]) -> list[SessionResult]:
        """Load the details of the sessions on this page. One that vanished since the search is left out."""
        sessions = self._sessions([result.key for result in page])
        kept = [result for result in page if result.key in sessions]
        for result in kept:
            result.session = sessions[result.key]
        return kept

    def _sessions(self, keys: list[str]) -> dict[str, SessionMeta]:
        out: dict[str, SessionMeta] = {}
        for start in range(0, len(keys), 500):
            chunk = keys[start : start + 500]
            rows = self.conn.execute(
                f"SELECT * FROM sessions WHERE key IN ({','.join('?' * len(chunk))})",  # noqa: S608 - placeholders only
                chunk,
            )
            for row in rows:
                out[row["key"]] = Repo._meta(row)
        return {key: out[key] for key in keys if key in out}


__all__ = ["Hit", "Search", "SearchPage", "SessionResult", "segments"]
