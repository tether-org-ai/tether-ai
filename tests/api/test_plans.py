"""Plans over HTTP: build, preview, apply as a job, undo (SDD 11.3, 13.4; FR-SAFE-01 to 08)."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.adapters.fakes import FakeAdapter
from tests.api.conftest import Api, signed_in_api
from tests.engine.plans import NOW
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import SessionRef
from tether.domain.operations import FileAction, GuardSpec, PreviewItem, SessionCheck, VerifySpec, WritePlan
from tether.engine.files import state_of
from tether.services.writes import WriteContext

pytestmark = pytest.mark.usefixtures("gate_open")


def fake_registry(root: Path, version: str | None = "1.1.0") -> tuple[Registry, FakeAdapter]:
    adapter = FakeAdapter(root, version)
    return Registry(adapters={"fake": LoadedAdapter("fake", adapter, set(adapter.capabilities))}), adapter


def touch(context: WriteContext, params: dict[str, Any]) -> WritePlan:
    """A plan that writes `params["text"]` to a file in the fake profile's folder."""
    path = context.root_of("fake:main") / params["name"]
    action = (
        FileAction(kind="replace", path=path, content=params["text"].encode(), expected_hash=state_of(path))
        if path.exists()
        else FileAction(kind="create", path=path, content=params["text"].encode())
    )
    return WritePlan(
        id="builder-id",
        kind="touch",
        title=f"Write {params['name']}",
        actions=[action],
        guards=[GuardSpec(agent="fake", profile_id="fake:main")],
        verify=VerifySpec(),
        preview=[PreviewItem(path=path, change="change", summary="Write the file", diff="+ secret-text")],
        created_at=NOW,
    )


@contextmanager
def writes_api(tmp_path: Path, *, enabled: bool = True, version: str | None = "1.1.0") -> Iterator[tuple[Api, Path]]:
    agent = tmp_path / "agent"
    agent.mkdir()
    registry, _ = fake_registry(agent, version)
    with signed_in_api(registry, tmp_path) as api:
        api.services.settings.enable_writes = enabled
        api.services.writes.builders["touch"] = touch
        yield api, agent


@pytest.fixture
def api(tmp_path: Path) -> Iterator[tuple[Api, Path]]:
    with writes_api(tmp_path) as made:
        yield made


def build(client: TestClient, name: str = "a.txt", text: str = "hello") -> dict[str, Any]:
    response = client.post("/api/plans/touch", json={"name": name, "text": text})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def apply_and_wait(api: Api, plan_id: str) -> dict[str, Any]:
    response = api.client.post(f"/api/plans/{plan_id}/apply")
    assert response.status_code == 202, response.text
    job = api.services.jobs.wait(response.json()["job_id"], timeout=30)
    assert job is not None
    return api.client.get(f"/api/jobs/{job.id}").json()  # type: ignore[no-any-return]


def test_a_plan_goes_through_preview_apply_and_undo(api: tuple[Api, Path]) -> None:
    world, agent = api

    plan = build(world.client)
    assert plan["title"] == "Write a.txt"
    assert plan["id"] != "builder-id"
    assert plan["preview"][0]["diff"] == "+ secret-text"
    assert not (agent / "a.txt").exists()  # a preview changes nothing
    assert world.client.get(f"/api/plans/{plan['id']}").json()["title"] == "Write a.txt"

    job = apply_and_wait(world, plan["id"])
    assert (job["status"], job["error"]) == ("done", None)
    assert (agent / "a.txt").read_text() == "hello"

    (operation,) = world.client.get("/api/operations").json()["operations"]
    assert (operation["title"], operation["status"], operation["undoable"]) == ("Write a.txt", "applied", True)

    undo = world.client.post(f"/api/operations/{operation['id']}/undo", json={})
    assert undo.status_code == 202
    assert world.services.jobs.wait(undo.json()["job_id"], timeout=30).status == "done"  # type: ignore[union-attr]
    assert not (agent / "a.txt").exists()
    history = world.client.get("/api/operations").json()["operations"]
    assert [(o["title"], o["status"]) for o in history] == [("Undo: Write a.txt", "applied"), ("Write a.txt", "undone")]
    assert history[0]["undo_of"] == operation["id"]
    assert history[0]["undoable"] is True  # an undo can be undone


def test_the_journal_keeps_no_file_contents(api: tuple[Api, Path]) -> None:
    world, _ = api
    apply_and_wait(world, build(world.client)["id"])

    with world.services.history() as conn:
        stored = conn.execute("SELECT plan_json FROM operations").fetchone()[0]

    assert "secret-text" not in stored
    assert "hello" not in stored


def test_writes_are_off_until_they_are_switched_on(tmp_path: Path) -> None:
    with writes_api(tmp_path, enabled=False) as (world, _):
        for method, path in [
            ("post", "/api/plans/touch"),
            ("post", "/api/plans/p/apply"),
            ("post", "/api/operations/o/undo"),
        ]:
            response = getattr(world.client, method)(path)
            assert (response.status_code, response.json()["code"]) == (403, "WRITES_DISABLED")


def test_an_unknown_kind_of_plan_is_refused(api: tuple[Api, Path]) -> None:
    response = api[0].client.post("/api/plans/teleport", json={})

    assert (response.status_code, response.json()["code"]) == (422, "UNSUPPORTED")


def test_a_plan_that_does_not_exist_is_a_404(api: tuple[Api, Path]) -> None:
    world, _ = api

    assert world.client.get("/api/plans/nope").json()["code"] == "NOT_FOUND"
    assert world.client.post("/api/plans/nope/apply").json()["code"] == "NOT_FOUND"
    assert world.client.post("/api/operations/nope/undo", json={}).json()["code"] == "NOT_FOUND"


def test_a_plan_expires_after_ten_minutes(api: tuple[Api, Path]) -> None:
    world, agent = api
    plan = build(world.client)
    world.services.writes.clock = lambda: datetime.now(UTC) + timedelta(minutes=11)

    for response in (world.client.get(f"/api/plans/{plan['id']}"), world.client.post(f"/api/plans/{plan['id']}/apply")):
        assert (response.status_code, response.json()["code"]) == (410, "PLAN_EXPIRED")
    assert not (agent / "a.txt").exists()


def test_a_file_that_changed_since_the_plan_stops_the_apply(api: tuple[Api, Path]) -> None:
    world, agent = api
    (agent / "a.txt").write_text("old")
    plan = build(world.client)
    (agent / "a.txt").write_text("changed by someone else")

    response = world.client.post(f"/api/plans/{plan['id']}/apply")

    assert (response.status_code, response.json()["code"]) == (409, "HASH_CONFLICT")
    assert (agent / "a.txt").read_text() == "changed by someone else"


def test_an_agent_in_use_stops_the_apply(api: tuple[Api, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    world, agent = api
    plan = build(world.client)
    adapter = world.services.registry.adapters["fake"].adapter
    monkeypatch.setattr(adapter, "is_live", lambda _profile: True)

    response = world.client.post(f"/api/plans/{plan['id']}/apply")

    assert (response.status_code, response.json()["code"]) == (409, "LIVE_TARGET")
    assert not (agent / "a.txt").exists()


def test_a_plan_outside_the_agents_folders_is_refused(api: tuple[Api, Path], tmp_path: Path) -> None:
    world, _ = api

    def elsewhere(context: WriteContext, params: dict[str, Any]) -> WritePlan:
        plan = touch(context, params)
        action = FileAction(kind="create", path=tmp_path / "elsewhere.txt", content=b"x")
        return plan.model_copy(update={"actions": [action]})

    world.services.writes.builders["elsewhere"] = elsewhere
    plan = world.client.post("/api/plans/elsewhere", json={"name": "a", "text": "x"})

    assert (plan.status_code, plan.json()["code"]) == (403, "PATH_NOT_ALLOWED")


def test_a_newer_agent_version_is_not_warned_about_and_blocks_nothing(tmp_path: Path) -> None:
    with writes_api(tmp_path, version="9.9.9") as (world, agent):
        plan = build(world.client)

        assert not any("9.9.9" in warning for warning in plan["warnings"])
        assert apply_and_wait(world, plan["id"])["status"] == "done"
        assert (agent / "a.txt").exists()


def test_a_write_that_fails_its_check_is_put_back_and_says_why(api: tuple[Api, Path]) -> None:
    world, agent = api

    def checked(context: WriteContext, params: dict[str, Any]) -> WritePlan:
        plan = touch(context, params)
        ref = SessionRef(agent="fake", profile_id="fake:main", native_id="s1")
        return plan.model_copy(update={"verify": VerifySpec(sessions=[SessionCheck(ref=ref, messages=5)])})

    world.services.writes.builders["checked"] = checked
    plan = world.client.post("/api/plans/checked", json={"name": "a.txt", "text": "hello"}).json()

    job = apply_and_wait(world, plan["id"])

    assert (job["status"], job["error_code"]) == ("failed", "VERIFY_FAILED")
    assert not (agent / "a.txt").exists()
    (operation,) = world.client.get("/api/operations").json()["operations"]
    assert (operation["status"], operation["undoable"]) == ("rolled_back", False)


def test_an_undo_names_the_files_that_changed_since_and_waits_for_a_forced_yes(api: tuple[Api, Path]) -> None:
    world, agent = api
    apply_and_wait(world, build(world.client)["id"])
    (op,) = world.client.get("/api/operations").json()["operations"]
    (agent / "a.txt").write_text("edited after")

    refused = world.client.post(f"/api/operations/{op['id']}/undo", json={})

    assert (refused.status_code, refused.json()["code"]) == (409, "HASH_CONFLICT")
    assert refused.json()["errors"] == [{"path": str(agent / "a.txt")}]
    assert (agent / "a.txt").read_text() == "edited after"

    forced = world.client.post(f"/api/operations/{op['id']}/undo", json={"force": True})
    assert world.services.jobs.wait(forced.json()["job_id"], timeout=30).status == "done"  # type: ignore[union-attr]
    assert not (agent / "a.txt").exists()


def test_history_pages(api: tuple[Api, Path]) -> None:
    world, _ = api
    for name in ("a", "b", "c"):
        apply_and_wait(world, build(world.client, name)["id"])

    page = world.client.get("/api/operations", params={"limit": 2, "offset": 1}).json()["operations"]

    assert [o["title"] for o in page] == ["Write b", "Write a"]


def test_the_server_started_read_only_refuses_before_anything_else(tmp_path: Path) -> None:
    with writes_api(tmp_path) as (world, _):
        world.services.settings.read_only = True
        response = world.client.post("/api/plans/touch", json={"name": "a", "text": "x"})

        assert response.json()["code"] == "READ_ONLY_MODE"
