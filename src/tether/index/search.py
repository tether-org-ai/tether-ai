"""Run a search over index.db (SDD 7.4).

Filters become SQL conditions on `sessions`. Words and phrases become one quoted FTS5 MATCH. Hits are ranked by
bm25, grouped by session (best three per session), and shown with a 12-token snippet. Sessions are ordered by their
best hit. Markers around the matched words in a snippet are control characters, never HTML: the text of a message can
contain anything, so the screen decides how to draw a match.
"""

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from tether.domain.session import SessionMeta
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


@dataclass
class SessionResult:
    session: SessionMeta
    hits: list[Hit] = field(default_factory=list)
    title_match: bool = False
    score: float = 0.0


@dataclass
class SearchPage:
    total: int
    results: list[SessionResult]
    problems: tuple[str, ...] = ()


def _like(value: str) -> str:
    """A LIKE pattern matching `value` anywhere, with its own `%` and `_` taken literally (use ESCAPE '\\')."""
    return "%" + value.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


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
        # A session belongs to an account through its own profile, through the account named inside its file, or
        # through a Claude Desktop account that lists it.
        clause = (
            "SELECT id FROM profiles WHERE lower(coalesce(email, '')) LIKE ? ESCAPE '\\' "
            "OR lower(coalesce(display_name, '')) LIKE ? ESCAPE '\\' OR lower(coalesce(label, '')) LIKE ? ESCAPE '\\' "
            "OR account_uuid = ?"
        )
        per = []
        for account in query.accounts:
            per.append(
                f"(s.profile_id IN ({clause}) OR s.account_uuid IN (SELECT account_uuid FROM profiles WHERE "  # noqa: S608 - `clause` is constant; input reaches only the `?` parameters
                f"account_uuid IS NOT NULL AND (lower(coalesce(email, '')) LIKE ? ESCAPE '\\' OR account_uuid = ?)) "
                f"OR EXISTS (SELECT 1 FROM json_each(s.listed_in) WHERE value IN ({clause})))"
            )
            like = _like(account)
            params += [like, like, like, account, like, account, like, like, like, account]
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
        where, params = session_filters(query)
        if query.has_text:
            ordered = self._with_title_matches(query, where, params, self._text_results(query, where, params))
        else:
            ordered = self._filtered_sessions(where, params)
        page = ordered[offset : offset + limit]
        return SearchPage(total=len(ordered), results=page, problems=query.problems)

    # --- no words: the filters alone ------------------------------------------------------------

    def _filtered_sessions(self, where: str, params: list[object]) -> list[SessionResult]:
        rows = self.conn.execute(f"SELECT s.key FROM sessions s WHERE {where} ORDER BY s.updated_at DESC", params)  # noqa: S608 - `where` is built from fixed fragments
        return [SessionResult(session=meta) for meta in self._sessions([r["key"] for r in rows]).values()]

    # --- words and phrases ----------------------------------------------------------------------

    def _text_results(self, query: Query, where: str, params: list[object]) -> list[SessionResult]:
        # `role:` narrows which messages match; it is a condition on the message, not on the session.
        role_where = f" AND f.role IN ({','.join('?' * len(query.roles))})" if query.roles else ""
        sql = (
            f"SELECT f.session_key AS key, f.message_id, f.role, f.ts, "  # noqa: S608 - fixed fragments only
            f"snippet(messages_fts, 0, '{MARK_ON}', '{MARK_OFF}', '…', {SNIPPET_TOKENS}) AS snip, "
            "bm25(messages_fts) AS score "
            "FROM messages_fts f JOIN sessions s ON s.key = f.session_key "
            f"WHERE messages_fts MATCH ? AND {where}{role_where} ORDER BY score LIMIT {MAX_TEXT_HITS}"
        )
        by_session: dict[str, list[Hit]] = {}
        for row in self.conn.execute(sql, [match_expression(query.terms), *params, *query.roles]):
            hits = by_session.setdefault(row["key"], [])
            if len(hits) < HITS_PER_SESSION:
                hits.append(Hit(row["message_id"], row["role"], row["ts"], segments(row["snip"]), row["score"]))
        sessions = self._sessions(list(by_session))
        results = [
            SessionResult(session=sessions[key], hits=hits, score=hits[0].score)
            for key, hits in by_session.items()
            if key in sessions
        ]
        # bm25 is lower for better matches; ties go to the more recently active session.
        results.sort(key=lambda r: (r.score, _neg(r.session.updated_at)))
        return results

    # --- title and path --------------------------------------------------------------------------

    def _with_title_matches(
        self, query: Query, where: str, params: list[object], text: list[SessionResult]
    ) -> list[SessionResult]:
        """Sessions whose title or folder contains every term go first, newest first, then the text hits by rank.
        A session found both ways appears once, at the top, with its text hits attached."""
        conditions = " AND ".join(
            "(lower(coalesce(s.title, '')) LIKE ? ESCAPE '\\' OR lower(coalesce(s.cwd, '')) LIKE ? ESCAPE '\\')"
            for _ in query.terms
        )
        like = [_like(term.text) for term in query.terms for _ in range(2)]
        rows = self.conn.execute(
            f"SELECT s.key FROM sessions s WHERE {where} AND {conditions} ORDER BY s.updated_at DESC",  # noqa: S608 - fixed fragments
            [*params, *like],
        )
        title_keys = [row["key"] for row in rows]
        if not title_keys:
            return text
        found = {r.session.key: r for r in text}
        missing = self._sessions([k for k in title_keys if k not in found])
        first: list[SessionResult] = []
        for key in title_keys:
            result = found.get(key) or SessionResult(session=missing[key])
            result.title_match = True
            first.append(result)
        taken = set(title_keys)
        return first + [r for r in text if r.session.key not in taken]

    # --- helpers --------------------------------------------------------------------------------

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


def _neg(moment: datetime) -> float:
    return -moment.timestamp()


__all__ = ["Hit", "Search", "SearchPage", "SessionResult", "segments"]
