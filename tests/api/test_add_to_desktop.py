"""Add a shared session straight to a Claude Desktop account (FR-SHR-04), and what Tether.ai says about its folder."""

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tests.api.test_transfer import CLAUDE_SESSIONS, CODEX_SESSION, desktop_accounts, key_of, profile_of, wait
from tests.engine.test_snapshot import tree
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.index.repo import Repo
from tether.infra.settings import HomeMap
from tether.services.sharing import build_package

pytestmark = pytest.mark.usefixtures("gate_open")

HOST = Path("/home/me")


@pytest.fixture
def both(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "codex/0.177.4")
    claude, codex = ClaudeAdapter(home=home, env={}, platform="linux"), CodexAdapter(home=home, env={})
    registry = Registry(
        adapters={
            "claude": LoadedAdapter("claude", claude, set(claude.capabilities)),
            "codex": LoadedAdapter("codex", codex, set(codex.capabilities)),
        }
    )
    with signed_in_api(registry, tmp_path, home) as api:
        api.services.settings.enable_writes = True
        yield api


def package_of(api: Api, native_id: str) -> str:
    with api.services.index() as conn:
        meta = Repo(conn).get_session(key_of(api, native_id))
    assert meta is not None
    built = build_package(api.services.reader.read(meta), shared_by="Dana", now=datetime(2026, 12, 18, tzinfo=UTC))
    return str(api.client.post("/api/packages", content=built.content).json()["manifest"]["package_id"])


def plan_add(api: Api, native_id: str, target: str, cwd: str = "/work/new-folder") -> dict[str, Any]:
    plan = api.client.post(
        "/api/plans/import", json={"package": package_of(api, native_id), "target": target, "cwd": cwd}
    )
    assert plan.status_code == 200, plan.text
    return plan.json()  # type: ignore[no-any-return]


@pytest.mark.parametrize("native_id", [CODEX_SESSION, CLAUDE_SESSIONS[2]], ids=["from-codex", "from-claude"])
def test_a_shared_session_is_added_to_the_chosen_desktop_account_and_undo_removes_it(both: Api, native_id: str) -> None:
    api = both
    account = desktop_accounts(api)[1]
    before = tree(api.home)

    plan = plan_add(api, native_id, account)
    assert tree(api.home) == before
    assert wait(api, api.client.post(f"/api/plans/{plan['id']}/apply"))["status"] == "done"

    created = [p for p in set(tree(api.home)) - set(before) if p.endswith((".json", ".jsonl"))]
    assert sorted(p.rsplit(".", 1)[-1] for p in created) == ["json", "jsonl"], "one transcript and one pointer"
    transcript, pointer = (next(api.home / p for p in created if p.endswith(end)) for end in (".jsonl", ".json"))
    data = json.loads(pointer.read_text(encoding="utf-8"))
    assert (data["cliSessionId"], data["cwd"]) == (transcript.stem, "/work/new-folder")
    # The index reads it from the Claude Code store, so that is the session the "Shared by" label has to be on.
    (shared,) = api.client.get("/api/sessions", params={"shared": True}).json()["items"]
    assert shared["shared_by"] == "Dana"
    assert api.client.get(f"/api/sessions/{shared['key']}").json()["listed_in"] == [account]

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_the_preview_says_where_in_claude_the_session_goes(both: Api) -> None:
    code = plan_add(both, CODEX_SESSION, profile_of(both, "claude"))
    desktop = plan_add(both, CODEX_SESSION, desktop_accounts(both)[0])

    assert code["title"].endswith(" to Claude Code")
    assert desktop["title"].endswith(" to Claude Desktop")
    assert any("sidebar" in item["summary"] for item in desktop["preview"])
    assert any("does not show in Claude Desktop" in w for w in code["warnings"])
    assert any("restart Claude Desktop" in w for w in desktop["warnings"])


def _missing(plan: dict[str, Any]) -> bool:
    return any("is not a folder on this computer" in w for w in plan["warnings"])


@pytest.mark.parametrize("kind", ["import", "transfer"])
def test_in_a_container_a_folder_is_looked_for_where_the_home_is_mounted(both: Api, kind: str) -> None:
    api = both
    (api.home / "scraping").mkdir()
    api.services.settings.home_map = HomeMap(HOST, api.home)

    def plan(folder: str) -> dict[str, Any]:
        target = profile_of(api, "claude")
        if kind == "import":
            return plan_add(api, CODEX_SESSION, target, folder)
        body = {"session": key_of(api, CODEX_SESSION), "target": target, "cwd": folder}
        return api.client.post("/api/plans/transfer", json=body).json()  # type: ignore[no-any-return]

    assert not _missing(plan("/home/me/scraping"))
    assert _missing(plan("/home/me/not-there"))
    assert not _missing(plan("/srv/elsewhere")), "outside the mounted home the container cannot tell"
