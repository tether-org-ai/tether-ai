"""The search box language (SDD 7.4): plain words, "exact phrases" and filters.

    refresh token "rate limit" agent:codex project:billing after:2026-11-01

Words and phrases must all match (AND). Filters narrow which sessions are searched; the same filter given twice
means either value. `agent:`, `account:`, `project:` and `after:` are filters, and so is `role:` (`user`, `assistant` or
`tool`), which narrows whose messages the words are looked for in. Anything else with a colon, such as
`http://x` or `foo:bar`, is an ordinary word, and a filter with an invalid value is dropped and reported in
`Query.problems` rather than silently searching for something else.
"""

from dataclasses import dataclass, field
from datetime import date

FILTER_KEYS = ("agent", "account", "project", "after", "role")
ROLES = ("user", "assistant", "tool")


@dataclass(frozen=True)
class Term:
    text: str
    phrase: bool = False


@dataclass(frozen=True)
class Query:
    terms: tuple[Term, ...] = ()
    agents: tuple[str, ...] = ()
    accounts: tuple[str, ...] = ()
    projects: tuple[str, ...] = ()
    after: date | None = None
    roles: tuple[str, ...] = ()
    problems: tuple[str, ...] = field(default=())

    @property
    def has_text(self) -> bool:
        return bool(self.terms)

    @property
    def is_empty(self) -> bool:
        return not (self.terms or self.agents or self.accounts or self.projects or self.after or self.roles)


def _split(raw: str) -> list[tuple[str, bool]]:
    """Cut the input into (piece, was_quoted). A quote opens a piece that runs to the next quote, or to the end if the
    user never closed it. A `key:"two words"` value stays attached to its key."""
    pieces: list[tuple[str, bool]] = []
    i, n = 0, len(raw)
    while i < n:
        if raw[i].isspace():
            i += 1
            continue
        if raw[i] == '"':
            j = raw.find('"', i + 1)
            j = n if j == -1 else j
            pieces.append((raw[i + 1 : j], True))
            i = j + 1
            continue
        j = i
        while j < n and not raw[j].isspace():
            if raw[j] == '"' and raw[i:j].endswith(":"):
                k = raw.find('"', j + 1)
                k = n if k == -1 else k
                pieces.append((raw[i:j] + raw[j + 1 : k], False))
                j = k + 1
                break
            j += 1
        else:
            pieces.append((raw[i:j], False))
        i = j
    return pieces


def _searchable(text: str) -> bool:
    """FTS5 tokenizes on letters and digits. A term with none of either can match nothing, so it is dropped."""
    return any(ch.isalnum() for ch in text)


def parse(raw: str) -> Query:
    terms: list[Term] = []
    values: dict[str, list[str]] = {key: [] for key in FILTER_KEYS}
    problems: list[str] = []
    after: date | None = None
    for piece, quoted in _split(raw):
        if not quoted:
            key, sep, value = piece.partition(":")
            key = key.lower()
            if sep and key in FILTER_KEYS:
                value = value.strip()
                if not value:
                    problems.append(f"{key}: needs a value")
                elif key == "role":
                    if value.lower() in ROLES:
                        values[key].append(value.lower())
                    else:
                        problems.append(f"role: expects user, assistant or tool, not {value!r}")
                elif key == "after":
                    try:
                        after = date.fromisoformat(value)
                    except ValueError:
                        problems.append(f"after: expects a date like 2026-11-01, not {value!r}")
                else:
                    values[key].append(value)
                continue
        if _searchable(piece):
            terms.append(Term(piece.strip(), phrase=quoted))
    return Query(
        terms=tuple(terms),
        agents=tuple(v.lower() for v in values["agent"]),
        accounts=tuple(values["account"]),
        projects=tuple(values["project"]),
        after=after,
        roles=tuple(values["role"]),
        problems=tuple(problems),
    )


def match_expression(terms: tuple[Term, ...]) -> str:
    """An FTS5 MATCH string. Every term is a quoted string, so FTS operators and punctuation in user input (AND, NEAR,
    `-`, `*`, `:`) are plain text, and a double quote is escaped by doubling it."""
    return " ".join('"' + term.text.replace('"', '""') + '"' for term in terms)
