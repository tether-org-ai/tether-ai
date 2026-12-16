import re
from typing import Any

from fastapi.testclient import TestClient

from tests.api.conftest import Api


def search(client: TestClient, q: str, **params: Any) -> dict[str, Any]:
    response = client.get("/api/search", params={"q": q, **params})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def a_word_and_its_session(api: Api) -> tuple[str, str, str]:
    """A distinctive word from the index, the session it is in, and the message it is in."""
    with api.services.index() as conn:
        row = conn.execute(
            "SELECT session_key, message_id, text FROM messages_fts WHERE length(text) > 200 LIMIT 1"
        ).fetchone()
    word = max(re.findall(r"[a-z]{6,}", row["text"].lower()), key=len)
    return word, row["session_key"], row["message_id"]


def test_search_needs_a_session(api_over_fixtures: Api) -> None:
    signed_out = TestClient(api_over_fixtures.client.app, base_url="http://localhost")
    assert signed_out.get("/api/search", params={"q": "x"}).status_code == 401


def test_a_word_finds_its_session_with_a_snippet_that_marks_the_match(api_over_fixtures: Api) -> None:
    word, key, message_id = a_word_and_its_session(api_over_fixtures)
    body = search(api_over_fixtures.client, word)
    assert body["total"] >= 1
    result = next(r for r in body["results"] if r["session"]["key"] == key)
    assert result["session"]["agent_name"] == "Claude"
    hit = next(h for h in result["hits"] if h["message_id"] == message_id)
    matched = [seg["text"].lower() for seg in hit["snippet"] if seg["match"]]
    assert word in matched
    assert all(set(seg) == {"text", "match"} for seg in hit["snippet"])
    assert "\x02" not in str(hit), "markers become segments"
    assert "<mark" not in str(hit), "never HTML"


def test_filters_in_the_query_narrow_the_search_and_bad_ones_are_reported(api_over_fixtures: Api) -> None:
    word, _, _ = a_word_and_its_session(api_over_fixtures)
    client = api_over_fixtures.client
    assert search(client, f"{word} agent:codex")["total"] == 0
    assert search(client, f"{word} agent:claude")["total"] >= 1
    bad = search(client, f"{word} after:yesterday")
    assert bad["problems"] == ["after: expects a date like 2026-11-01, not 'yesterday'"]
    assert bad["total"] >= 1, "the rest of the query still runs"


def test_filters_alone_list_sessions_without_hits(api_over_fixtures: Api) -> None:
    body = search(api_over_fixtures.client, "project:Downloads")
    assert body["total"] == 1
    assert body["results"][0]["hits"] == []


def test_search_pages_and_refuses_silly_sizes(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    everything = search(client, "agent:claude")
    first = search(client, "agent:claude", limit=2)
    second = search(client, "agent:claude", limit=2, offset=2)
    assert [r["session"]["key"] for r in first["results"] + second["results"]] == [
        r["session"]["key"] for r in everything["results"][:4]
    ]
    assert first["total"] == everything["total"]
    for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"q": "x" * 501}):
        assert client.get("/api/search", params=params).status_code == 422


def test_search_syntax_characters_in_the_query_are_plain_text_not_an_error(api_over_fixtures: Api) -> None:
    for q in ('"unclosed', "AND OR NOT", "a*", "(", "'; DROP TABLE sessions; --", ""):
        assert search(api_over_fixtures.client, q)["total"] >= 0
    with api_over_fixtures.services.index() as conn:
        assert conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 6


def test_the_response_says_how_the_query_was_read(api_over_fixtures: Api) -> None:
    query = 'refresh "rate limit" agent:Claude account:me@x.com project:billing after:2026-11-01 role:Tool'
    body = search(api_over_fixtures.client, query)
    assert body["query"] == {
        "terms": [{"text": "refresh", "phrase": False}, {"text": "rate limit", "phrase": True}],
        "agents": ["claude"],
        "accounts": ["me@x.com"],
        "projects": ["billing"],
        "after": "2026-11-01",
        "roles": ["tool"],
    }


def test_a_query_with_no_filters_or_a_bad_one_reads_as_empty_filters(api_over_fixtures: Api) -> None:
    plain = search(api_over_fixtures.client, "hello")["query"]
    assert plain == {
        "terms": [{"text": "hello", "phrase": False}],
        "agents": [],
        "accounts": [],
        "projects": [],
        "after": None,
        "roles": [],
    }
    bad = search(api_over_fixtures.client, "hello after:yesterday")
    assert bad["query"]["after"] is None
    assert bad["problems"]
    assert search(api_over_fixtures.client, "")["query"]["terms"] == []
