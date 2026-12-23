"""Move and copy a Claude Desktop session to the other account (FR-ACC-04, FR-ACC-07)."""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.engine.test_snapshot import tree

pytestmark = pytest.mark.usefixtures("gate_open")

SESSIONS = ".config/Claude/claude-code-sessions"
FIRST = "5fcd6b96-b54b-4ee5-a59e-4ed0524a2029"
SECOND = "77ab51ba-70a8-410f-a2c8-16c10b538c7d"
LOCAL = "local_82e02610-8396-44c1-a785-d880ca8e0498"
CLI = "2cd4a07e-aabd-4749-a76c-ff895fd69b29"


def wait(api: Api, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    job = api.services.jobs.wait(response.json()["job_id"], timeout=60)
    assert job is not None
    return api.client.get(f"/api/jobs/{job.id}").json()  # type: ignore[no-any-return]


def profile_of(api: Api, account: str) -> str:
    with api.services.index() as conn:
        row = conn.execute("SELECT id FROM profiles WHERE root LIKE ?", (f"%{account}%",)).fetchone()
    return str(row[0])


def session_in(api: Api, native_id: str) -> str:
    """The key of a session as the Claude Code store lists it; the accounts that list it are in `listed_in`."""
    api.client.get("/api/sessions")  # the first read scans
    with api.services.index() as conn:
        row = conn.execute("SELECT key FROM sessions WHERE native_id = ?", (native_id,)).fetchone()
    return str(row[0])


def pointers(api: Api, account: str) -> list[Path]:
    return sorted((api.home / SESSIONS / account).glob("*/local_*.json"))


def sessions_of(api: Api, profile: str) -> list[str]:
    """The titles the list shows for one account."""
    return [s["title"] for s in api.client.get("/api/sessions", params={"account": profile}).json()["items"]]


def rescan(api: Api) -> None:
    scanner = api.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()


def test_move_puts_the_pointer_in_the_other_account_and_undo_puts_it_back(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    second = profile_of(api, SECOND)
    key = session_in(api, CLI)
    before = tree(api.home)

    plan = api.client.post("/api/plans/account_move", json={"session": key, "target": second})

    assert plan.status_code == 200, plan.text
    assert any("earlier thinking" in w for w in plan.json()["warnings"])
    assert tree(api.home) == before
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert LOCAL not in [p.stem for p in pointers(api, FIRST)]
    assert LOCAL in [p.stem for p in pointers(api, SECOND)]
    moved = next(p for p in pointers(api, SECOND) if p.stem == LOCAL)
    assert json.loads(moved.read_text())["cliSessionId"] == CLI
    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_a_fork_of_a_desktop_session_is_in_its_accounts_list_and_undo_takes_it_out(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    first = profile_of(api, FIRST)
    key = session_in(api, CLI)
    before, listed = tree(api.home), sessions_of(api, first)

    plan = api.client.post("/api/plans/fork", json={"session": key, "title": "My fork"})

    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert sorted(sessions_of(api, first)) == sorted([*listed, "My fork"])
    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_deleting_a_desktop_session_leaves_none_of_its_parts_and_undo_brings_all_back(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    first = profile_of(api, FIRST)
    current = next(api.home.rglob(f"{CLI}.jsonl"))
    old = current.with_name("99999999-8888-7777-6666-555555555555.jsonl")
    old.write_bytes(current.read_bytes().replace(CLI.encode(), old.stem.encode()))
    os.utime(old, (1_790_000_000, 1_790_000_000))
    pointer = next(p for p in pointers(api, FIRST) if p.stem == LOCAL)
    pointer.write_text(json.dumps({**json.loads(pointer.read_text()), "priorCliSessionIds": [old.stem]}))
    rescan(api)
    key = session_in(api, CLI)
    before, listed = tree(api.home), sessions_of(api, first)
    total = api.client.get("/api/sessions").json()["total"]

    plan = api.client.post("/api/plans/delete", json={"session": key})

    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert not [p for p in (current, old, pointer) if p.exists()]
    rescan(api)
    assert len(sessions_of(api, first)) == len(listed) - 1
    assert api.client.get("/api/sessions").json()["total"] == total - 1, "no earlier part comes back as a session"
    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_copy_makes_a_second_independent_session_and_leaves_the_first(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    second = profile_of(api, SECOND)
    key = session_in(api, CLI)
    before = tree(api.home)
    original = next(p for p in pointers(api, FIRST) if p.stem == LOCAL).read_bytes()

    plan = api.client.post("/api/plans/account_copy", json={"session": key, "target": second})

    assert plan.status_code == 200, plan.text
    assert any("separate session" in w for w in plan.json()["warnings"])
    assert any("earlier thinking" in w for w in plan.json()["warnings"])
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert next(p for p in pointers(api, FIRST) if p.stem == LOCAL).read_bytes() == original
    (fresh,) = [p for p in pointers(api, SECOND) if p.stem not in {LOCAL, "local_ef93fb5c-e9e1-4df8-a261-7e0c050e9b1c"}]
    data = json.loads(fresh.read_text())
    assert data["sessionId"] == fresh.stem != LOCAL
    assert data["cliSessionId"] != CLI
    assert "remoteMcpServersConfig" not in data
    new = next(api.home.rglob(f"{data['cliSessionId']}.jsonl"))
    lines = new.read_text().splitlines()
    assert all(json.loads(line).get("sessionId", data["cliSessionId"]) == data["cliSessionId"] for line in lines)
    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_a_move_to_an_account_that_has_the_session_or_to_a_config_folder_is_refused(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    first = profile_of(api, FIRST)
    key = session_in(api, CLI)
    with api.services.index() as conn:
        folder = str(conn.execute("SELECT id FROM profiles WHERE root LIKE '%/.claude'").fetchone()[0])

    same = api.client.post("/api/plans/account_move", json={"session": key, "target": first})
    config = api.client.post("/api/plans/account_move", json={"session": key, "target": folder})
    none = api.client.post("/api/plans/account_move", json={"session": key})

    assert (same.status_code, same.json()["code"]) == (422, "INVALID_REQUEST")
    assert (config.status_code, config.json()["code"]) == (422, "UNSUPPORTED")
    assert (none.status_code, none.json()["code"]) == (422, "INVALID_REQUEST")


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write in a folder whatever its mode")
def test_a_copy_to_an_account_whose_folder_is_read_only_is_refused_when_planned_and_changes_nothing(
    api_over_fixtures: Api,
) -> None:
    """Claude Desktop's folder is read-only in the sample Compose file: the plan says so and nothing is half-written."""
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    second = profile_of(api, SECOND)
    key = session_in(api, CLI)
    before = tree(api.home)
    folders = {folder: folder.stat().st_mode for folder in (api.home / SESSIONS / SECOND).iterdir()}
    for folder in folders:
        folder.chmod(0o500)
    try:
        plan = api.client.post("/api/plans/account_copy", json={"session": key, "target": second})
    finally:
        for folder, mode in folders.items():
            folder.chmod(mode)

    assert (plan.status_code, plan.json()["code"]) == (403, "NOT_WRITABLE")
    assert str(api.home / SESSIONS / SECOND) in plan.json()["detail"]
    assert "read-only" in plan.json()["detail"]
    assert tree(api.home) == before


def test_a_copy_to_a_desktop_account_from_a_container_goes_ahead_with_a_caution(
    api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Claude Desktop cannot be seen from a container; a copy only makes new files, so it is a caution, not a stop."""
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    monkeypatch.setenv("TETHER_CONTAINER", "1")
    second = profile_of(api, SECOND)
    key = session_in(api, CLI)

    plan = api.client.post("/api/plans/account_copy", json={"session": key, "target": second})

    assert plan.status_code == 200, plan.text
    assert any("Claude Desktop cannot be checked from a container" in c for c in plan.json()["cautions"])
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"


def test_the_thinking_caution_is_given_only_when_both_organizations_are_known_and_differ() -> None:
    from tether.domain.identity import AccountInfo, Profile
    from tether.services.account_plans import _org_warning

    def account(org: str | None) -> Profile:
        return Profile(
            id="p", agent="claude", kind="desktop-account", root=Path("/x"), account=AccountInfo(org_uuid=org)
        )

    assert any("earlier thinking" in w for w in _org_warning(account("a"), account("b")))
    assert _org_warning(account("a"), account("a")) == []
    assert _org_warning(account("a"), account(None)) == []
