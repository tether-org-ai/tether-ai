"""What the filters of the search box can be, to suggest them while one is typed (SDD 7.4).

Each value is written the way a person would type it: an agent's id, an account's e-mail or name, a folder's name. Its
count is what searching for that filter alone finds, so it covers the sessions archived in their agent, as search does.
The session list has facets of its own (`listing.facets`): they leave the archived ones out and name accounts by id.
"""

import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath

from tether.index.account import RESOLVED_PROFILE

LIMIT = 200
"""The most values offered for one filter: the ones with most sessions."""


@dataclass(frozen=True)
class FilterValue:
    value: str
    """What to type after the filter's colon."""
    count: int
    """The sessions that filter finds."""
    name: str | None = None
    """What else the value is known as, such as the name of the account with this e-mail."""


@dataclass(frozen=True)
class FilterValues:
    agents: list[FilterValue]
    accounts: list[FilterValue]
    projects: list[FilterValue]


def filter_values(conn: sqlite3.Connection) -> FilterValues:
    return FilterValues(agents=_agents(conn), accounts=_accounts(conn), projects=_projects(conn))


def _can_be_typed(value: str) -> bool:
    """The search box has no way to write a double quote inside a value, nor spaces around it."""
    return value != "" and '"' not in value and value == value.strip()


def _ranked(values: list[FilterValue]) -> list[FilterValue]:
    return sorted(values, key=lambda v: (-v.count, v.value.lower(), v.value))


def _agents(conn: sqlite3.Connection) -> list[FilterValue]:
    rows = conn.execute("SELECT agent, count(*) FROM sessions WHERE hidden = 0 GROUP BY agent")
    return _ranked([FilterValue(agent, count) for agent, count in rows])


def _accounts(conn: sqlite3.Connection) -> list[FilterValue]:
    """One value per e-mail, or per name for an account with none. The places that share an account (Claude Code and
    Claude Desktop) are one value, because `account:` finds the sessions of all of them."""
    rows = conn.execute(
        "SELECT p.email, p.display_name, p.title, count(*) AS n "  # noqa: S608 - fixed fragments
        f"FROM sessions s JOIN profiles p ON p.id = {RESOLVED_PROFILE} WHERE s.hidden = 0 GROUP BY p.id"
    ).fetchall()
    titles: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for email, _, title, n in rows:
        value = email or title
        if _can_be_typed(value):
            titles[value][title] += n

    def count(value: str) -> int:
        """By the rule `account:` filters with: a piece of the e-mail, the name or the title, in any case."""
        piece = value.lower()
        return sum(n for *texts, n in rows if any(piece in (text or "").lower() for text in texts))

    return _ranked(
        [
            FilterValue(value, count(value), ", ".join(t for t, _ in names.most_common() if t and t != value) or None)
            for value, names in titles.items()
        ]
    )[:LIMIT]


def _projects(conn: sqlite3.Connection) -> list[FilterValue]:
    """One value per folder name. `project:` finds a piece of the path in any case, so names that differ only in case
    are one value, and the count is of every path that has the name in it. They are ranked by the sessions in the
    folder itself: a home folder is in nearly every path, and would come first by its count."""
    paths = conn.execute(
        "SELECT cwd, count(*) FROM sessions WHERE hidden = 0 AND cwd IS NOT NULL AND cwd != '' GROUP BY cwd"
    ).fetchall()
    own: Counter[str] = Counter()
    for path, n in paths:
        own[PurePosixPath(path).name] += n
    names: dict[str, str] = {}
    ranks: Counter[str] = Counter()
    for name, n in sorted(own.items(), key=lambda entry: (-entry[1], entry[0])):
        if _can_be_typed(name):
            names.setdefault(name.lower(), name)
            ranks[name.lower()] += n
    lowered = [(path.lower(), n) for path, n in paths]
    return [
        FilterValue(names[piece], sum(n for path, n in lowered if piece in path))
        for piece in sorted(names, key=lambda piece: (-ranks[piece], piece))[:LIMIT]
    ]
