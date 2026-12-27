"""Full-text search over every session (SDD 7.4, FR-SES-03)."""

import sqlite3
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from tether.api.deps import IndexDep
from tether.api.sessions import SessionSummary, summary_of
from tether.domain.identity import AGENT_NAMES
from tether.index import listing
from tether.index.filter_values import FilterValue, filter_values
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
    match_count: int
    """How many of the session's messages match. `hits` holds only the best few of them."""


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


class SearchFacet(BaseModel):
    value: str
    count: int
    """The matching messages, or the sessions found by title alone, that have this value."""


class SearchFacets(BaseModel):
    """What the matches hold, to narrow them by. Each list is counted with every filter but its own, so choosing
    one value leaves the others on offer."""

    agents: list[SearchFacet]
    """Agent ids, the biggest first."""
    projects: list[SearchFacet]
    """Folder names, the biggest first."""


class SearchResponse(BaseModel):
    query: ParsedQuery
    total: int
    matches: int
    """The matching messages in all the sessions found, over every page."""
    facets: SearchFacets
    results: list[SearchResult]
    problems: list[str]
    """Parts of the query that were ignored, such as a filter with a bad date."""


class FilterChoice(BaseModel):
    value: str
    """What to type after the filter's colon."""
    count: int
    """The sessions that filter finds, the archived ones included."""
    name: str | None = None
    """What else the value is known as: an agent's name, or the name of the account with this e-mail."""


class FilterChoices(BaseModel):
    """What the filters of the search box can be, to suggest them while one is typed. The ones with most sessions
    first."""

    agents: list[FilterChoice]
    accounts: list[FilterChoice]
    projects: list[FilterChoice]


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
            match_count=r.matches,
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
    facets = SearchFacets(
        agents=[SearchFacet(value=f.value, count=f.count) for f in page.agents],
        projects=[SearchFacet(value=f.value, count=f.count) for f in page.projects],
    )
    return SearchResponse(
        query=parsed,
        total=page.total,
        matches=page.matches,
        facets=facets,
        results=results,
        problems=list(page.problems),
    )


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


@router.get("/search/filters")
def search_filters(conn: IndexDep) -> FilterChoices:
    values = filter_values(conn)

    def choices(items: list[FilterValue], names: dict[str, str] | None = None) -> list[FilterChoice]:
        return [FilterChoice(value=i.value, count=i.count, name=(names or {}).get(i.value) or i.name) for i in items]

    return FilterChoices(
        agents=choices(values.agents, AGENT_NAMES),
        accounts=choices(values.accounts),
        projects=choices(values.projects),
    )
