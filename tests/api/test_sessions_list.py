import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.api.conftest import Api
from tether.domain.identity import SessionRef
from tether.domain.session import SessionMeta, SessionSource
from tether.index.repo import Repo

# The scrubber picks new names on every run, so the CLI account's name is read from the fixture.
_CLI_NAME = json.loads((Path(__file__).parents[1] / "fixtures/home/claude/2.1.339/.claude.json").read_text())[
    "oauthAccount"
]["displayName"]

POINTER_OF_ARCHIVED = "local_d7afa19a-b296-4261-aa15-53e5ff43b65e"

ALL = 5  # and a sixth, archived in Claude Desktop, which the list leaves out
ON_THE_CLI_ACCOUNT = 2  # the other three show the second Desktop account (ADR-10, account precedence)...
FIRST = "claude:desktop/5fcd6b96-b54b-4ee5-a59e-4ed0524a2029/3ff63760-5a88-48b5-ac20-414dcb70e90e"
SECOND = "claude:desktop/77ab51ba-70a8-410f-a2c8-16c10b538c7d/a8ffa4fc-fb02-4909-a4a7-f924de796c64"
LISTED = {FIRST: 2, SECOND: 1, "claude:~/.claude": 2}  # ...which lists one: it ran the other two in the terminal


def listing(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get("/api/sessions", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def keys(page: dict[str, Any]) -> list[str]:
    return [item["key"] for item in page["items"]]


def test_the_list_needs_a_session(api_over_fixtures: Api) -> None:
    signed_out = TestClient(api_over_fixtures.client.app, base_url="http://localhost")
    assert signed_out.get("/api/sessions").status_code == 401
    assert signed_out.get("/api/sessions/abc").status_code == 401


def test_every_session_is_listed_newest_first_with_what_the_screen_needs(api_over_fixtures: Api) -> None:
    page = listing(api_over_fixtures.client)
    assert page["total"] == ALL
    assert page["next_cursor"] is None
    dates = [item["updated_at"] for item in page["items"]]
    assert dates == sorted(dates, reverse=True)
    first = page["items"][0]
    assert first["agent"] == "claude"
    assert first["agent_name"] == "Claude"
    assert first["started_in"] == "desktop"
    assert first["account_email"] == "user4@example.com"
    assert {"key", "title", "cwd", "message_count", "size_bytes", "models", "surfaces", "archived", "live"} <= set(
        first
    )
    assert "sources" not in first, "file paths belong to the detail, not to every row"


def test_pages_follow_the_cursor_without_repeating_or_skipping(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    everything = keys(listing(client))
    seen: list[str] = []
    page = listing(client, limit=2)
    seen += keys(page)
    pages = 1
    while page["next_cursor"]:
        page = listing(client, limit=2, cursor=page["next_cursor"])
        seen += keys(page)
        pages += 1
    assert pages == 3
    assert seen == everything
    assert page["total"] == ALL, "the total counts every match, not the page"


def test_a_session_added_while_paging_does_not_shift_the_next_page(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    first = listing(client, limit=2)
    with api_over_fixtures.services.index() as conn:
        meta = SessionMeta(
            ref=SessionRef(agent="claude", profile_id="claude:~/.claude", native_id="brand-new"),
            title="Brand new",
            created_at=datetime(2026, 12, 16, tzinfo=UTC),
            updated_at=datetime(2026, 12, 16, tzinfo=UTC),
            message_count=1,
            size_bytes=1,
            sources=[SessionSource(role="transcript", path=api_over_fixtures.home / "x.jsonl")],
            fingerprint="f",
        )
        Repo(conn).upsert_session(meta)
    second = listing(client, limit=2, cursor=first["next_cursor"])
    original = keys(listing(client, sort="updated", limit=100))
    assert keys(second) == original[3:5], "the new session is at the top and the second page carries on"


def test_sorting_by_every_column_in_both_directions(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    for sort, field in (("messages", "message_count"), ("size", "size_bytes"), ("created", "created_at")):
        for order in ("asc", "desc"):
            values = [item[field] for item in listing(client, sort=sort, order=order)["items"]]
            assert values == sorted(values, reverse=order == "desc"), (sort, order)
    titles = [item["title"].lower() for item in listing(client, sort="title", order="asc")["items"]]
    assert titles == sorted(titles)


def test_a_cursor_works_for_ascending_order_too(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    everything = keys(listing(client, sort="messages", order="asc"))
    page = listing(client, sort="messages", order="asc", limit=4)
    rest = listing(client, sort="messages", order="asc", limit=4, cursor=page["next_cursor"])
    assert keys(page) + keys(rest) == everything


def test_filters_narrow_the_list(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    assert listing(client, agent="claude")["total"] == ALL
    assert listing(client, agent="codex")["total"] == 0
    assert listing(client, project="Downloads")["total"] == 1
    assert listing(client, project="dir9")["total"] == 2
    assert listing(client, model="opus")["total"] == 1
    assert listing(client, account="user4@example.com")["total"] == ON_THE_CLI_ACCOUNT
    for profile, count in LISTED.items():
        assert listing(client, account=profile)["total"] == count, profile
    assert listing(client, account="nobody")["total"] == 0
    assert listing(client, agent=["codex", "claude"])["total"] == ALL, "the same filter twice means either value"


def test_the_date_range_is_inclusive_of_both_days(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    assert listing(client, after="2026-12-01")["total"] == 2
    assert listing(client, before="2026-11-23")["total"] == 3, "a session active during 23 November is in"
    assert listing(client, after="2026-11-22", before="2026-11-23")["total"] == 2
    assert listing(client, after="2027-01-01")["total"] == 0


def test_a_bad_cursor_or_parameter_is_an_error_not_a_crash(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    page = listing(client, limit=2)
    for params in (
        {"cursor": "not-a-cursor"},
        {"cursor": page["next_cursor"], "sort": "size"},
        {"cursor": page["next_cursor"], "order": "asc"},
        {"limit": 0},
        {"limit": 101},
        {"sort": "colour"},
        {"after": "yesterday"},
    ):
        response = client.get("/api/sessions", params=params)
        assert response.status_code == 422, params
        assert response.json()["code"] == "INVALID_REQUEST"


def test_one_session_comes_with_its_resume_command_and_source_files(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    key = keys(listing(client))[-1]
    response = client.get(f"/api/sessions/{key}")
    assert response.status_code == 200
    body = response.json()
    assert body["key"] == key
    assert "claude" in (body["resume_command"] or "")
    assert [s["role"] for s in body["sources"]][:1] == ["transcript"]


def test_an_unknown_session_is_not_found(api_over_fixtures: Api) -> None:
    response = api_over_fixtures.client.get("/api/sessions/0000000000000000")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_a_hidden_session_is_neither_listed_nor_found(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    key = keys(listing(client))[0]
    with api_over_fixtures.services.index() as conn:
        conn.execute("UPDATE sessions SET hidden = 1 WHERE key = ?", (key,))
    assert key not in keys(listing(client))
    assert client.get(f"/api/sessions/{key}").status_code == 404


def test_an_archived_session_is_not_listed_or_counted_until_it_is_unarchived(api_over_fixtures: Api) -> None:
    """The fixture has one session archived in Claude Desktop."""
    client = api_over_fixtures.client
    everything = listing(client, archived=True)
    (archived,) = [item["key"] for item in everything["items"] if item["archived"]]
    page = listing(client)
    assert archived not in keys(page)
    assert page["total"] == everything["total"] - 1
    assert facets(client)["agents"][0]["count"] == page["total"]
    assert client.get(f"/api/sessions/{archived}").json()["archived"] is True, "its own page still opens"

    (pointer,) = api_over_fixtures.home.glob(f".config/Claude/claude-code-sessions/*/*/{POINTER_OF_ARCHIVED}.json")
    pointer.write_text(json.dumps({**json.loads(pointer.read_text()), "isArchived": False}))
    index = pointer.parent / "archived-sessions.idx"
    data = json.loads(index.read_text())
    index.write_text(json.dumps({**data, "archived": [i for i in data["archived"] if i != POINTER_OF_ARCHIVED]}))
    scanner = api_over_fixtures.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()

    assert archived in keys(listing(client))
    assert facets(client)["agents"][0]["count"] == everything["total"]


def test_a_project_with_only_archived_sessions_is_not_offered_until_one_is_active(api_over_fixtures: Api) -> None:
    api = api_over_fixtures

    def offered() -> dict[str, int]:
        return {project["value"]: project["count"] for project in facets(api.client)["projects"]}

    _add(api, "old-1", cwd=Path("/work/finished"), archived=True)
    _add(api, "old-2", cwd=Path("/work/finished"), archived=True)
    _add(api, "old-3", cwd=Path("/work/going"), archived=True)
    _add(api, "new-1", cwd=Path("/work/going"))
    assert "/work/finished" not in offered()
    assert offered()["/work/going"] == 1, "only the active session counts"

    _add(api, "old-2", cwd=Path("/work/finished"), archived=False)
    assert offered()["/work/finished"] == 1


def test_a_session_shows_the_title_of_its_account(api_over_fixtures: Api) -> None:
    with api_over_fixtures.services.index() as conn:
        conn.execute("UPDATE profiles SET display_name = 'Work'")
        Repo(conn).refresh_titles()
    assert {i["account_name"] for i in listing(api_over_fixtures.client)["items"]} == {"Work"}


def facets(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get("/api/sessions/facets", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_the_facets_need_a_session(api_over_fixtures: Api) -> None:
    signed_out = TestClient(api_over_fixtures.client.app, base_url="http://localhost")
    assert signed_out.get("/api/sessions/facets").status_code == 401


def _add(api: Api, native_id: str, **fields: Any) -> None:
    profile = fields.pop("profile_id", "claude:~/.claude")
    meta = SessionMeta(
        ref=SessionRef(agent=fields.pop("agent", "claude"), profile_id=profile, native_id=native_id),
        title=native_id,
        created_at=datetime(2026, 12, 16, tzinfo=UTC),
        updated_at=datetime(2026, 12, 16, tzinfo=UTC),
        message_count=1,
        size_bytes=1,
        sources=[SessionSource(role="transcript", path=api.home / f"{native_id}.jsonl")],
        fingerprint="f",
        **fields,
    )
    with api.services.index() as conn:
        Repo(conn).upsert_session(meta)


def test_the_facets_count_every_visible_session_for_each_filter(api_over_fixtures: Api) -> None:
    body = facets(api_over_fixtures.client)
    assert body["agents"] == [{"value": "claude", "count": ALL, "name": "Claude"}]
    assert {a["value"]: a["count"] for a in body["accounts"]} == LISTED
    assert sum(LISTED.values()) == ALL
    assert {a["value"]: a["name"] for a in body["accounts"]} == {
        FIRST: f"{_CLI_NAME} · user4@example.com",
        SECOND: "Account1",
        "claude:~/.claude": "Claude Code",
    }
    assert {m["value"]: m["count"] for m in body["models"]} == {"claude-sonnet-5-5": 4, "claude-opus-5-5": 1}
    assert len(body["projects"]) == ALL
    assert all(project["count"] == 1 for project in body["projects"])


def test_a_facet_value_is_one_the_matching_filter_accepts(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    body = facets(client)
    for kind, param in (("agents", "agent"), ("accounts", "account"), ("projects", "project"), ("models", "model")):
        for facet in body[kind]:
            assert listing(client, **{param: facet["value"]})["total"] == facet["count"], (kind, facet)


def test_the_commonest_values_come_first(api_over_fixtures: Api) -> None:
    for index in range(3):
        _add(api_over_fixtures, f"busy-{index}", cwd=Path("/work/busy"), models=["claude-opus-5-5"])
    body = facets(api_over_fixtures.client)
    assert body["projects"][0] == {"value": "/work/busy", "count": 3, "name": None}
    assert body["models"][0]["value"] == "claude-opus-5-5"
    counts = [m["count"] for m in body["models"]]
    assert counts == sorted(counts, reverse=True)


def test_sessions_without_a_folder_or_model_add_no_empty_value(api_over_fixtures: Api) -> None:
    _add(api_over_fixtures, "bare")
    body = facets(api_over_fixtures.client)
    assert all(project["value"] != "" for project in body["projects"])
    assert all(model["value"] != "" for model in body["models"])
    assert body["agents"][0]["count"] == ALL + 1


def test_hidden_sessions_are_not_counted(api_over_fixtures: Api) -> None:
    _add(api_over_fixtures, "secret", cwd=Path("/work/hidden"), models=["gone-model"])
    with api_over_fixtures.services.index() as conn:
        conn.execute("UPDATE sessions SET hidden = 1 WHERE native_id = 'secret'")
    body = facets(api_over_fixtures.client)
    assert body["agents"][0]["count"] == ALL
    assert all(project["value"] != "/work/hidden" for project in body["projects"])
    assert all(model["value"] != "gone-model" for model in body["models"])


def test_each_filter_offers_at_most_fifty_values(api_over_fixtures: Api) -> None:
    for index in range(60):
        _add(api_over_fixtures, f"many-{index}", cwd=Path(f"/work/p{index:02d}"), models=[f"model-{index:02d}"])
    body = facets(api_over_fixtures.client)
    assert len(body["projects"]) == len(body["models"]) == 50


def test_facets_of_a_second_agent_and_account(api_over_fixtures: Api) -> None:
    with api_over_fixtures.services.index() as conn:
        conn.execute(
            "INSERT INTO profiles (id, agent, kind, root, display_name, detected_at) "
            "VALUES ('codex:~/.codex', 'codex', 'cli', '/c', 'Work', '2026-01-01T00:00:00Z')"
        )
    _add(api_over_fixtures, "x1", agent="codex", profile_id="codex:~/.codex")
    body = facets(api_over_fixtures.client)
    assert {a["value"]: a["name"] for a in body["agents"]} == {"claude": "Claude", "codex": "Codex"}
    assert {a["value"] for a in body["accounts"]} == {*LISTED, "Work"}


def _two_agents(api: Api) -> None:
    """Besides the fixture's Claude sessions: two of Codex, in one folder each, with a model Claude does not have."""
    with api.services.index() as conn:
        conn.execute(
            "INSERT INTO profiles (id, agent, kind, root, display_name, detected_at) "
            "VALUES ('codex:~/.codex', 'codex', 'cli', '/c', 'Work', '2026-01-01T00:00:00Z')"
        )
        Repo(conn).refresh_titles()
    for name, model in (("x1", "gpt-a"), ("x2", "gpt-b")):
        _add(api, name, agent="codex", profile_id="codex:~/.codex", cwd=Path(f"/work/{name}"), models=[model])


def values(body: dict[str, Any], kind: str) -> dict[str, int]:
    return {facet["value"]: facet["count"] for facet in body[kind]}


def test_a_filter_offers_only_what_fits_the_other_filters(api_over_fixtures: Api) -> None:
    _two_agents(api_over_fixtures)
    client = api_over_fixtures.client

    codex = facets(client, agent="codex")
    assert values(codex, "accounts") == {"Work": 2}
    assert values(codex, "projects") == {"/work/x1": 1, "/work/x2": 1}
    assert values(codex, "models") == {"gpt-a": 1, "gpt-b": 1}
    assert values(facets(client, agent="claude"), "accounts") == LISTED

    narrower = facets(client, agent="codex", project="/work/x1")
    assert values(narrower, "models") == {"gpt-a": 1}
    by_model = facets(client, model="gpt-b")
    assert (values(by_model, "agents"), values(by_model, "projects")) == ({"codex": 1}, {"/work/x2": 1})


def test_a_filter_keeps_offering_its_own_other_values(api_over_fixtures: Api) -> None:
    """Several values of one filter can be chosen, so what is chosen in it does not narrow it."""
    _two_agents(api_over_fixtures)
    client = api_over_fixtures.client
    everything = facets(client)
    for kind, param in (("agents", "agent"), ("accounts", "account"), ("projects", "project"), ("models", "model")):
        for facet in everything[kind]:
            assert facets(client, **{param: facet["value"]})[kind] == everything[kind], (kind, facet)


def test_each_count_is_what_the_list_shows_when_the_value_is_added(api_over_fixtures: Api) -> None:
    _two_agents(api_over_fixtures)
    client = api_over_fixtures.client
    for chosen in ({"agent": "claude"}, {"account": SECOND}, {"model": "claude-sonnet-5-5"}, {"before": "2026-12-15"}):
        body = facets(client, **chosen)
        for kind, param in (("agents", "agent"), ("accounts", "account"), ("projects", "project"), ("models", "model")):
            for facet in body[kind] if param not in chosen else []:
                total = listing(client, **{**chosen, param: facet["value"]})["total"]
                assert total == facet["count"] > 0, (chosen, kind, facet)


def test_the_facets_say_how_new_and_how_shared_the_sessions_are(api_over_fixtures: Api) -> None:
    _two_agents(api_over_fixtures)
    client = api_over_fixtures.client
    with api_over_fixtures.services.index() as conn:
        conn.execute(
            "UPDATE sessions SET shared_by = 'Dana', shared_at = '2026-12-16T00:00:00Z' WHERE native_id = 'x1'"
        )

    codex = facets(client, agent="codex", after="2030-01-01")
    assert codex["newest"].startswith("2026-12-16T00:00:00"), "the period does not narrow itself"
    assert codex["shared"] == 0, "but it narrows the rest"
    assert facets(client, agent="codex")["shared"] == 1
    assert facets(client, agent="claude")["shared"] == 0
    assert values(facets(client, shared=True), "agents") == {"codex": 1}
    assert facets(client, agent="nobody")["newest"] is None


def test_every_row_carries_a_preview_of_the_latest_message(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    seen = 0
    for item in listing(client)["items"]:
        messages = client.get(f"/api/sessions/{item['key']}/messages").json()["items"]
        said = [
            " ".join(" ".join(b["text"] for b in m["blocks"] if b["type"] == "text").split())
            for m in messages
            if m["role"] in ("user", "assistant")
        ]
        latest = next((text for text in reversed(said) if text), "")
        # an answer is shown without its Markdown signs
        shown, full = (re.sub(r"[\s`*#>-]", "", text) for text in (item["preview"] or "", latest))
        assert full.startswith(shown), item["key"]
        assert bool(shown) == bool(full), item["key"]
        seen += bool(shown)
    assert seen >= 1, "at least one fixture session has a message"
