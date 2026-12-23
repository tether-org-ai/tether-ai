import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.api.conftest import Api
from tether.infra.settings import HomeMap
from tether.services.jobs import JobContext


def accounts(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/accounts")
    assert response.status_code == 200
    found: list[dict[str, Any]] = response.json()["accounts"]
    return found


def listed_sessions(client: TestClient) -> list[dict[str, Any]]:
    """Every session, those archived in their agent too: an account holds them all."""
    response = client.get("/api/sessions", params={"archived": True})
    assert response.status_code == 200
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def test_accounts_need_a_session(api_over_fixtures: Api) -> None:
    signed_out = TestClient(api_over_fixtures.client.app, base_url="http://localhost")
    assert signed_out.get("/api/accounts").status_code == 401
    assert signed_out.get("/api/jobs/1").status_code == 401


def test_every_profile_is_listed_with_its_account_and_session_count(api_over_fixtures: Api) -> None:
    found = accounts(api_over_fixtures.client)
    assert [a["kind"] for a in found] == ["config-dir", "desktop-account", "desktop-account"]
    code = found[0]
    assert (code["agent"], code["agent_name"], code["id"]) == ("claude", "Claude", "claude:~/.claude")
    assert code["email"] == "user4@example.com"
    unlisted = [s for s in listed_sessions(api_over_fixtures.client) if not s["listed_in"] and not s["archived"]]
    assert code["sessions"] == len(unlisted) == 2, "the sessions a Desktop account lists are counted there"
    assert code["writable"] is False, "writes are off until the person turns them on"
    assert {"title", "display_name", "org_name", "account_uuid", "org_uuid", "agent_version", "root"} <= set(code)


def test_a_profile_is_writable_when_its_agent_can_change_things_and_writes_are_on(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    assert all(a["writable"] for a in accounts(api.client))
    api.services.settings.enable_writes = False
    assert not any(a["writable"] for a in accounts(api.client))


def test_a_desktop_account_counts_the_sessions_its_folder_lists(api_over_fixtures: Api) -> None:
    """The transcripts sit in the config folder (ADR-10); a Desktop account owns the ones whose pointers it holds."""
    client = api_over_fixtures.client
    found = accounts(client)
    sessions = listed_sessions(client)
    desktop = [a for a in found if a["kind"] == "desktop-account"]
    for account in desktop:
        expected = sum(1 for s in sessions if account["id"] in s["listed_in"] and not s["archived"])
        assert account["sessions"] == expected, account["id"]
    assert any(a["sessions"] > 0 for a in desktop), "the fixture has Desktop pointers, so some account lists sessions"


def test_a_profile_is_titled_with_its_accounts_name_or_a_number(api_over_fixtures: Api) -> None:
    found = accounts(api_over_fixtures.client)

    for account in found:
        if account["display_name"]:
            assert account["title"] == account["display_name"], account["id"]
        else:
            assert re.fullmatch(r"Account\d+", account["title"]), (account["id"], account["title"])
    assert any(not a["display_name"] for a in found), "the fixture has an account that names no one"


def test_sessions_show_the_title_of_their_account_and_can_be_filtered_by_it(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    titles = {a["title"] for a in accounts(client)}
    everyone = listed_sessions(client)

    assert {s["account_name"] for s in everyone} <= titles
    assert all("profile_label" not in s for s in everyone), "there are no labels any more"
    title = everyone[0]["account_name"]
    expected = {s["key"] for s in everyone if s["account_name"] == title}
    filtered = client.get("/api/sessions", params={"account": title, "archived": True}).json()
    assert {s["key"] for s in filtered["items"]} == expected


def test_an_account_cannot_be_renamed_any_more(api_over_fixtures: Api) -> None:
    response = api_over_fixtures.client.patch("/api/accounts/claude:~/.claude", json={"label": "Work"})

    assert response.status_code in (404, 405)
    assert not api_over_fixtures.services.settings.config_file.exists()


def test_a_desktop_folder_without_sessions_is_hidden_until_it_has_one(api_over_fixtures: Api) -> None:
    shown = {a["id"] for a in accounts(api_over_fixtures.client)}
    folder = api_over_fixtures.home / ".config/Claude/claude-code-sessions" / ("1" * 8 + "-1111-4111-8111-" + "1" * 12)
    (folder / ("2" * 8 + "-2222-4222-8222-" + "2" * 12)).mkdir(parents=True)
    scanner = api_over_fixtures.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()

    assert {a["id"] for a in accounts(api_over_fixtures.client)} == shown


def test_a_desktop_account_with_only_archived_sessions_is_still_shown(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    before = {a["id"] for a in accounts(client)}
    with api_over_fixtures.services.index() as conn:
        conn.execute("UPDATE sessions SET archived = 1")

    found = accounts(client)

    assert {a["id"] for a in found} == before
    assert {a["sessions"] for a in found} == {0}, "Claude Desktop leaves archived sessions out of its list too"


def test_titles_survive_a_rescan_and_a_rebuilt_index(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    before = {a["id"]: a["title"] for a in accounts(client)}
    api_over_fixtures.services.data.index_db.unlink()
    for suffix in ("-wal", "-shm"):
        Path(f"{api_over_fixtures.services.data.index_db}{suffix}").unlink(missing_ok=True)
    scanner = api_over_fixtures.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()

    assert {a["id"]: a["title"] for a in accounts(client)} == before


def test_a_job_shows_its_progress_result_and_failure(api_over_fixtures: Api) -> None:
    client, runner = api_over_fixtures.client, api_over_fixtures.services.jobs

    def work(ctx: JobContext) -> dict[str, int]:
        ctx.progress(0.5, "halfway")
        return {"sessions": 3}

    done = runner.wait(runner.submit("scan", work).id, 5)
    assert done is not None
    body = client.get(f"/api/jobs/{done.id}").json()
    assert (body["kind"], body["status"], body["progress"], body["message"]) == ("scan", "done", 1.0, "halfway")
    assert body["result"] == {"sessions": 3}
    assert body["finished_at"] is not None

    def boom(ctx: JobContext) -> None:
        raise ValueError("nope")

    failed = runner.wait(runner.submit("export", boom).id, 5)
    assert failed is not None
    assert client.get(f"/api/jobs/{failed.id}").json()["error"] == "ValueError: nope"
    missing = client.get("/api/jobs/does-not-exist")
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")


def test_folders_read_inside_a_container_are_shown_with_host_paths(api_over_fixtures: Api) -> None:
    api_over_fixtures.services.settings.home_map = HomeMap(host=Path("/home/me"), container=api_over_fixtures.home)
    client = api_over_fixtures.client

    roots = [a["root"] for a in accounts(client)]
    assert roots
    assert all(root.startswith("/home/me/") for root in roots), roots

    key = listed_sessions(client)[0]["key"]
    sources = client.get(f"/api/sessions/{key}").json()["sources"]
    assert sources
    assert all(s["path"].startswith("/home/me/") for s in sources), sources
    assert client.get(f"/api/sessions/{key}").json()["resume_command"]
