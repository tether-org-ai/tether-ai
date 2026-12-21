import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import quote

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
    response = client.get("/api/sessions")
    assert response.status_code == 200
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def label_path(profile_id: str) -> str:
    return "/api/accounts/" + quote(profile_id, safe="/:")


def test_accounts_need_a_session(api_over_fixtures: Api) -> None:
    signed_out = TestClient(api_over_fixtures.client.app, base_url="http://localhost")
    assert signed_out.get("/api/accounts").status_code == 401
    assert signed_out.patch("/api/accounts/x", json={"label": "a"}).status_code == 401
    assert signed_out.get("/api/jobs/1").status_code == 401


def test_every_profile_is_listed_with_its_account_and_session_count(api_over_fixtures: Api) -> None:
    found = accounts(api_over_fixtures.client)
    assert [a["kind"] for a in found] == ["config-dir", "desktop-account", "desktop-account"]
    code = found[0]
    assert (code["agent"], code["agent_name"], code["id"]) == ("claude", "Claude", "claude:~/.claude")
    assert code["email"] == "user4@example.com"
    assert code["sessions"] == 6
    assert code["writable"] is False, "writes are off until the person turns them on"
    assert code["sessions"] == len(listed_sessions(api_over_fixtures.client)), "the CLI profile owns every transcript"
    assert {"label", "display_name", "org_name", "account_uuid", "org_uuid", "agent_version", "root"} <= set(code)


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
        expected = sum(1 for s in sessions if account["id"] in s["listed_in"])
        assert account["sessions"] == expected, account["id"]
    assert any(a["sessions"] > 0 for a in desktop), "the fixture has Desktop pointers, so some account lists sessions"


def test_a_label_is_saved_in_config_toml_and_shows_at_once(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    response = client.patch(label_path("claude:~/.claude"), json={"label": "  Work (Max)  "})
    assert response.status_code == 200
    assert response.json()["label"] == "Work (Max)", "surrounding spaces are dropped"
    config = api_over_fixtures.services.settings.config_file
    assert tomllib.loads(config.read_text())["labels"] == {"claude:~/.claude": "Work (Max)"}
    assert accounts(client)[0]["label"] == "Work (Max)"
    everyone = client.get("/api/sessions").json()["items"]
    labelled = {s["key"] for s in everyone if s["profile_label"] == "Work (Max)"}
    assert 0 < len(labelled) < len(everyone), "only the sessions of that account show its label"
    sessions = client.get("/api/sessions", params={"account": "Work"}).json()
    assert {s["key"] for s in sessions["items"]} == labelled, "sessions can be filtered by the label they show"
    assert sessions["total"] == len(labelled)


def test_a_label_survives_a_rescan_and_a_rebuilt_index(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    client.patch(label_path("claude:~/.claude"), json={"label": "Work"})
    api_over_fixtures.services.data.index_db.unlink()
    for suffix in ("-wal", "-shm"):
        Path(f"{api_over_fixtures.services.data.index_db}{suffix}").unlink(missing_ok=True)
    scanner = api_over_fixtures.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()
    assert accounts(client)[0]["label"] == "Work"


def test_a_desktop_account_can_be_labelled_though_its_id_has_slashes(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    desktop = next(a for a in accounts(client) if a["kind"] == "desktop-account")
    assert "/" in desktop["id"]
    response = client.patch(label_path(desktop["id"]), json={"label": "Personal"})
    assert response.status_code == 200
    assert next(a for a in accounts(client) if a["id"] == desktop["id"])["label"] == "Personal"


def test_clearing_a_label_removes_it_from_the_file(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    client.patch(label_path("claude:~/.claude"), json={"label": "Work"})
    for cleared in (None, "", "   "):
        client.patch(label_path("claude:~/.claude"), json={"label": "Work"})
        assert client.patch(label_path("claude:~/.claude"), json={"label": cleared}).json()["label"] is None
        config = api_over_fixtures.services.settings.config_file
        assert "labels" not in tomllib.loads(config.read_text())
        assert api_over_fixtures.services.settings.labels == {}


def test_bad_label_requests_are_refused_and_change_nothing(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    assert client.patch(label_path("nope"), json={"label": "x"}).status_code == 404
    for body in ({"label": "x" * 81}, {}, {"label": 5}, {"colour": "red"}):
        response = client.patch(label_path("claude:~/.claude"), json=body)
        assert response.status_code == 422, body
    assert not api_over_fixtures.services.settings.config_file.exists()
    assert accounts(client)[0]["label"] is None


def test_a_config_file_that_cannot_be_read_is_an_error_not_a_lost_file(api_over_fixtures: Api) -> None:
    config = api_over_fixtures.services.settings.config_file
    config.write_text("= broken =\n")
    response = api_over_fixtures.client.patch(label_path("claude:~/.claude"), json={"label": "x"})
    assert response.status_code == 500
    assert response.json()["code"] == "CONFIG_UNWRITABLE"
    assert config.read_text() == "= broken =\n"
    assert accounts(api_over_fixtures.client)[0]["label"] is None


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
