import sqlite3
from contextlib import closing
from datetime import date

import pytest

from tether.index.query import Term, match_expression, parse


def words(raw: str) -> list[tuple[str, bool]]:
    return [(t.text, t.phrase) for t in parse(raw).terms]


def test_words_and_phrases() -> None:
    assert words('refresh token "rate limit"') == [("refresh", False), ("token", False), ("rate limit", True)]
    assert words("") == []
    assert parse("   ").is_empty


def test_an_unclosed_quote_runs_to_the_end() -> None:
    assert words('find "the whole rest') == [("find", False), ("the whole rest", True)]


def test_the_four_filters() -> None:
    q = parse("bug agent:Codex account:me@x.com project:billing after:2026-11-01")
    assert words("bug") == [("bug", False)]
    assert [t.text for t in q.terms] == ["bug"]
    assert (q.agents, q.accounts, q.projects, q.after) == (("codex",), ("me@x.com",), ("billing",), date(2026, 11, 1))
    assert q.problems == ()


def test_filter_keys_are_case_insensitive_and_repeats_accumulate() -> None:
    q = parse("AGENT:codex Agent:claude")
    assert q.agents == ("codex", "claude")
    assert not q.has_text


def test_a_quoted_filter_value_may_hold_spaces() -> None:
    q = parse('project:"my repo" word')
    assert q.projects == ("my repo",)
    assert [t.text for t in q.terms] == ["word"]


def test_unknown_colons_are_ordinary_words() -> None:
    assert words("http://x.dev foo:bar") == [("http://x.dev", False), ("foo:bar", False)]


def test_bad_filter_values_are_dropped_and_reported() -> None:
    q = parse("after:yesterday agent: x")
    assert q.after is None
    assert q.agents == ()
    assert len(q.problems) == 2
    assert "after" in q.problems[0]
    assert [t.text for t in q.terms] == ["x"]


def test_a_quoted_filter_is_a_phrase_not_a_filter() -> None:
    assert words('"agent:codex"') == [("agent:codex", True)]
    assert parse('"agent:codex"').agents == ()


def test_terms_with_nothing_searchable_are_dropped() -> None:
    assert words("--- *** ok") == [("ok", False)]
    assert parse("---").is_empty


HOSTILE = [
    "AND",
    "a OR b",
    "NEAR(a b)",
    "col:value",
    "a*",
    "-x",
    '"',
    "'",
    "(",
    'x" OR "y',
    '"quoted""inner"',
    "sql'; drop",
]


@pytest.mark.parametrize("raw", HOSTILE)
def test_user_input_never_breaks_an_fts_match(raw: str) -> None:
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(text, tokenize = 'unicode61 remove_diacritics 2')")
        conn.execute("INSERT INTO t VALUES ('a b and or near x y quoted inner value sql drop')")
        expression = match_expression(parse(raw).terms)
        if expression:
            conn.execute("SELECT * FROM t WHERE t MATCH ?", (expression,)).fetchall()


def test_the_expression_quotes_every_term_and_doubles_inner_quotes() -> None:
    assert match_expression((Term("a b", True), Term('say "hi"'))) == '"a b" "say ""hi"""'
    assert match_expression(()) == ""


def test_the_role_filter_says_whose_messages_are_searched() -> None:
    q = parse("token role:User role:assistant")
    assert q.roles == ("user", "assistant")
    assert [t.text for t in q.terms] == ["token"]
    assert not parse("role:tool").has_text
    assert not parse("role:tool").is_empty


def test_a_role_that_is_not_one_is_dropped_and_reported() -> None:
    q = parse("token role:robot role:")
    assert q.roles == ()
    assert len(q.problems) == 2
    assert "role" in q.problems[0]
    assert "user, assistant or tool" in q.problems[0]
