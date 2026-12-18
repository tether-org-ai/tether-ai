"""Skill writes through the API: copy as a folder or a link, compatibility warnings, delete, and exact undo."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tests.engine.test_snapshot import tree
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry

pytestmark = pytest.mark.usefixtures("gate_open")

SKILL = """---
name: review
description: Review a change
allowed-tools: Read, Grep
---
Look at the diff.
"""


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    home = tmp_path / "home"
    skill = home / ".claude" / "skills" / "review"
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text(SKILL)
    (skill / "scripts" / "run.sh").write_text("echo hi\n")
    (home / ".claude.json").write_text("{}\n")
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "x"\n')
    claude, codex = ClaudeAdapter(home=home, env={}, platform="linux"), CodexAdapter(home=home, env={})
    registry = Registry(
        adapters={
            "claude": LoadedAdapter("claude", claude, set(claude.capabilities)),
            "codex": LoadedAdapter("codex", codex, set(codex.capabilities)),
        }
    )
    with signed_in_api(registry, tmp_path, home) as made:
        made.services.settings.enable_writes = True
        yield made


def wait(api: Api, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    job = api.services.jobs.wait(response.json()["job_id"], timeout=60)
    assert job is not None
    return api.client.get(f"/api/jobs/{job.id}").json()  # type: ignore[no-any-return]


def key_of(api: Api, agent: str) -> str:
    with api.services.index() as conn:
        return str(conn.execute("SELECT key FROM skills WHERE agent = ? AND name = 'review'", (agent,)).fetchone()[0])


def codex_profile(api: Api) -> str:
    with api.services.index() as conn:
        return str(conn.execute("SELECT id FROM profiles WHERE agent = 'codex'").fetchone()[0])


def undo_last(api: Api) -> None:
    operation = api.client.get("/api/operations").json()["operations"][0]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"


def test_copy_to_codex_makes_a_real_folder_and_names_what_codex_does_not_read(api: Api) -> None:
    before = tree(api.home)

    plan = api.client.post(
        "/api/plans/skill_copy",
        json={"keys": [key_of(api, "claude")], "targets": [{"profile_id": codex_profile(api)}]},
    )

    assert plan.status_code == 200, plan.text
    assert any("does not read `allowed-tools`" in w for w in plan.json()["warnings"])
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    copied = api.home / ".codex" / "skills" / "review"
    assert not copied.is_symlink()
    assert (copied / "SKILL.md").read_text() == SKILL
    assert (copied / "scripts" / "run.sh").read_text() == "echo hi\n"
    undo_last(api)
    assert tree(api.home) == before


def test_copy_as_a_link_points_at_the_original(api: Api) -> None:
    plan = api.client.post(
        "/api/plans/skill_copy",
        json={"keys": [key_of(api, "claude")], "targets": [{"profile_id": codex_profile(api)}], "mode": "symlink"},
    )

    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    link = api.home / ".codex" / "skills" / "review"
    assert link.is_symlink()
    assert link.resolve() == (api.home / ".claude" / "skills" / "review").resolve()


def test_a_skill_already_there_with_other_content_needs_overwrite(api: Api) -> None:
    other = api.home / ".codex" / "skills" / "review"
    other.mkdir(parents=True)
    (other / "SKILL.md").write_text("---\nname: review\n---\nold\n")
    before = tree(api.home)
    body = {"keys": [key_of(api, "claude")], "targets": [{"profile_id": codex_profile(api)}]}

    refused = api.client.post("/api/plans/skill_copy", json=body)
    plan = api.client.post("/api/plans/skill_copy", json={**body, "overwrite": True})
    assert plan.status_code == 200, plan.text

    assert (refused.status_code, refused.json()["code"]) == (422, "UNSUPPORTED")
    assert "already in" in refused.json()["detail"]
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert (other / "SKILL.md").read_text() == SKILL
    undo_last(api)
    assert tree(api.home) == before


def test_delete_takes_the_folder_away_and_undo_brings_it_back(api: Api) -> None:
    before = tree(api.home)

    plan = api.client.post("/api/plans/skill_delete", json={"keys": [key_of(api, "claude")]})

    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert not (api.home / ".claude" / "skills" / "review").exists()
    undo_last(api)
    assert tree(api.home) == before


def test_an_unknown_key_is_not_found_and_a_bad_mode_is_invalid(api: Api) -> None:
    gone = api.client.post("/api/plans/skill_delete", json={"keys": ["nope"]})
    bad = api.client.post(
        "/api/plans/skill_copy",
        json={"keys": [key_of(api, "claude")], "targets": [{"profile_id": codex_profile(api)}], "mode": "hardlink"},
    )

    assert (gone.status_code, gone.json()["code"]) == (404, "NOT_FOUND")
    assert (bad.status_code, bad.json()["code"]) == (422, "INVALID_REQUEST")
