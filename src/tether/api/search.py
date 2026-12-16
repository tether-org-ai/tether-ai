"""Full-text search over every session (SDD 7.4, FR-SES-03)."""

import sqlite3
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from tether.api.deps import IndexDep
from tether.api.sessions import SessionSummary, summary_of
from tether.index import listing
from tether.index.query import parse
from tether.index.search import Search

router = APIRouter(tags=["search"])
MAX_QUERY_CHARS = 500


class Segment(BaseModel):
    text: str
    match: bool
    """True for the words that matched. The text is plain: the screen decides how to draw a match."""


class SearchHit(BaseModel):
    message_id: str
    role: str
    timestamp: str
    snippet: list[Segment]


class SearchResult(BaseModel):
    session: SessionSummary
    hits: list[SearchHit]
    title_match: bool
    """The session was found by its title or folder, not only by message text."""


class QueryTerm(BaseModel):
    text: str
    phrase: bool
    """Written in double quotes: the words must appear together, in this order."""


class ParsedQuery(BaseModel):
    """How the server read the query, so the screen can show its filters as chips and rebuild the query without one."""

    terms: list[QueryTerm]
    agents: list[str]
    accounts: list[str]
    projects: list[str]
    after: date | None
    roles: list[str]
    """Whose messages the words are looked for in: `user`, `assistant` or `tool`. Empty means everyone's."""


class SearchResponse(BaseModel):
    query: ParsedQuery
    total: int
    results: list[SearchResult]
    problems: list[str]
    """Parts of the query that were ignored, such as a filter with a bad date."""


def run_search(conn: sqlite3.Connection, q: str, limit: int = 50, offset: int = 0) -> SearchResponse:
    """The search the route answers with, also used by `tether search`, so both give the same results."""
    query = parse(q)
    page = Search(conn).run(query, limit=limit, offset=offset)
    listed = listing.get_many(conn, [r.session.key for r in page.results])
    results = [
        SearchResult(
            session=summary_of(listed[r.session.key]),
            hits=[
                SearchHit(
                    message_id=h.message_id,
                    role=h.role,
                    timestamp=h.timestamp,
                    snippet=[Segment(text=seg.text, match=seg.match) for seg in h.snippet],
                )
                for h in r.hits
            ],
            title_match=r.title_match,
        )
        for r in page.results
        if r.session.key in listed
    ]
    parsed = ParsedQuery(
        terms=[QueryTerm(text=t.text, phrase=t.phrase) for t in query.terms],
        agents=list(query.agents),
        accounts=list(query.accounts),
        projects=list(query.projects),
        after=query.after,
        roles=list(query.roles),
    )
    return SearchResponse(query=parsed, total=page.total, results=results, problems=list(page.problems))


@router.get("/search")
def search(
    conn: IndexDep,
    q: Annotated[
        str, Query(max_length=MAX_QUERY_CHARS, description='Words, "phrases" and agent: account: project: after:')
    ] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SearchResponse:
    return run_search(conn, q, limit, offset)
