"""Add a shared session to an agent, and see who shared it (FR-SHR-04, FR-SHR-06, AC-13)."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.engine.test_snapshot import tree

pytestmark = pytest.mark.usefixtures("gate_open")

CLI = "2cd4a07e-aabd-4749-a76c-ff895fd69b29"


def wait(api: Api, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    job = api.services.jobs.wait(response.json()["job_id"], timeout=60)
    assert job is not None
    return api.client.get(f"/api/jobs/{job.id}").json()  # type: ignore[no-any-return]


def session_in(api: Api, native_id: str) -> tuple[str, str]:
    api.client.get("/api/sessions")
    with api.services.index() as conn:
        row = conn.execute("SELECT key, profile_id FROM sessions WHERE native_id = ?", (native_id,)).fetchone()
    return str(row[0]), str(row[1])


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def opened_package(api: Api, key: str) -> str:
    package = api.client.post(f"/api/sessions/{key}/share", json={"shared_by": "Dana", "hide": []})
    assert package.status_code == 200, package.text
    opened = api.client.post("/api/packages", content=package.content)
    assert opened.status_code == 201, opened.text
    return str(opened.json()["manifest"]["package_id"])


def test_a_shared_session_is_added_as_the_same_records_under_a_new_id(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    key, profile = session_in(api, CLI)
    package = opened_package(api, key)
    original = next(api.home.rglob(f"{CLI}.jsonl"))
    before = tree(api.home)

    plan = api.client.post("/api/plans/import", json={"package": package, "target": profile, "title": "From Dana"})

    assert plan.status_code == 200, plan.text
    assert tree(api.home) == before
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"

    (new,) = [p for p in api.home.rglob("*.jsonl") if p.stem != CLI and str(p.relative_to(api.home)) not in before]
    new_id = new.stem
    got, want = lines(new), lines(original)
    assert got[-1] == {"type": "custom-title", "customTitle": "From Dana", "sessionId": new_id}
    body = got[:-1]
    assert len(body) == len(want)
    for a, b in zip(body, want, strict=True):
        assert {k: v for k, v in a.items() if k != "sessionId"} == {k: v for k, v in b.items() if k != "sessionId"}
        assert a.get("sessionId", new_id) == new_id

    listed = api.client.get("/api/sessions", params={"shared": True}).json()
    assert [(i["title"], i["shared_by"]) for i in listed["items"]] == [("From Dana", "Dana")]

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before
    assert api.client.get("/api/sessions", params={"shared": True}).json()["total"] == 0


def test_the_label_comes_back_after_the_index_is_rebuilt(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    key, profile = session_in(api, CLI)
    package = opened_package(api, key)
    plan = api.client.post("/api/plans/import", json={"package": package, "target": profile})
    wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))

    api.services.settings.home.joinpath("index.db").unlink()
    scanner = api.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()

    listed = api.client.get("/api/sessions", params={"shared": True}).json()
    assert [i["shared_by"] for i in listed["items"]] == ["Dana"]


def test_the_sharers_folder_is_swapped_for_the_local_one(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True
    key, profile = session_in(api, CLI)
    package = opened_package(api, key)
    shown = api.client.get(f"/api/packages/{package}").json()["manifest"]["cwd"]

    plan = api.client.post("/api/plans/import", json={"package": package, "target": profile, "cwd": "/work/local-copy"})

    assert plan.status_code == 200, plan.text
    assert plan.json()["preview"][0]["path"].split("/")[-2] == "-work-local-copy"
    assert any(shown in w and "/work/local-copy" in w for w in plan.json()["warnings"])


@pytest.mark.parametrize(
    ("params", "code"),
    [({"package": "01J0000000000000000000000X"}, "INVALID_REQUEST"), ({}, "INVALID_REQUEST")],
)
def test_a_request_without_what_it_needs_is_refused(api_over_fixtures: Api, params: dict[str, str], code: str) -> None:
    api = api_over_fixtures
    api.services.settings.enable_writes = True

    refused = api.client.post("/api/plans/import", json=params)

    assert refused.status_code == 422
    assert refused.json()["code"] == code


def test_another_agents_session_is_refused_with_the_reason(api_over_fixtures: Api) -> None:
    from datetime import UTC, datetime

    from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource
    from tether.services.sharing import build_package

    api = api_over_fixtures
    api.services.settings.enable_writes = True
    _, profile = session_in(api, CLI)
    now = datetime(2026, 12, 18, tzinfo=UTC)
    codex = UIRSession(
        id="k",
        source=UIRSource(agent="codex", native_id="n"),
        cwd="/work/x",
        created_at=now,
        updated_at=now,
        messages=[UIRMessage(id="m", role="user", blocks=[TextBlock(text="hi")])],
    )
    opened = api.client.post("/api/packages", content=build_package(codex, shared_by="Dana", now=now).content)
    package = opened.json()["manifest"]["package_id"]

    refused = api.client.post("/api/plans/import", json={"package": package, "target": profile})

    assert refused.status_code == 422
    assert refused.json()["code"] == "UNSUPPORTED"
    assert "transfer between agents" in refused.json()["detail"]
