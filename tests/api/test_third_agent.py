"""An agent nobody has heard of is offered wherever its capabilities allow it: no list of agents in the code."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from tests.adapters.fakes import FakeAdapter
from tests.api.conftest import Api, signed_in_api
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.adapters.sdk.forking import ImportDraft
from tether.domain.identity import Profile
from tether.domain.operations import FileAction
from tether.domain.uir import UIRSession


class Taker(FakeAdapter):
    """A fake agent that can take a session from another one."""

    def plan_import(
        self,
        session: UIRSession,
        profile: Profile,
        cwd: str,
        new_id: str,
        title: str | None,
        closing_note: str | None = None,
    ) -> ImportDraft:
        body = session.model_dump_json().encode()
        return ImportDraft(new_id, [FileAction(kind="create", path=profile.root / f"{new_id}.jsonl", content=body)])


@pytest.fixture
def make(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Callable[[FakeAdapter, set[str]], Api]]:
    home = fixture_home("claude/2.1.339")
    opened = []

    def build(fake: FakeAdapter, capabilities: set[str]) -> Api:
        claude = ClaudeAdapter(home=home, env={}, platform="linux")
        registry = Registry(
            adapters={
                "claude": LoadedAdapter("claude", claude, set(claude.capabilities)),
                "fake": LoadedAdapter("fake", fake, capabilities),
            }
        )
        context = signed_in_api(registry, tmp_path, home)
        opened.append(context)
        api = context.__enter__()
        api.services.settings.enable_writes = True
        return api

    yield build
    for context in opened:
        context.__exit__(None, None, None)


def takers(api: Api) -> dict[str, bool]:
    accounts = api.client.get("/api/accounts").json()["accounts"]
    return {a["agent"]: a["takes_sessions"] for a in accounts}


def test_an_agent_that_can_take_a_session_is_offered_as_a_target(
    make: Callable[[FakeAdapter, set[str]], Api], tmp_path: Path
) -> None:
    root = tmp_path / "fake"
    root.mkdir()
    api = make(Taker(root), {"sessions.read", "sessions.write"})

    assert takers(api) == {"claude": True, "fake": True}
    key = next(s["key"] for s in api.client.get("/api/sessions").json()["items"] if s["agent"] == "claude" and s["cwd"])
    plan = api.client.post("/api/plans/transfer", json={"session": key, "target": "fake:main"})
    assert plan.status_code == 200, plan.text
    assert plan.json()["title"].endswith("to fake")


@pytest.mark.parametrize("taker", [True, False])
def test_an_agent_that_does_not_declare_writes_is_not_offered_and_is_refused(
    make: Callable[[FakeAdapter, set[str]], Api], tmp_path: Path, taker: bool
) -> None:
    root = tmp_path / "fake"
    root.mkdir()
    # a writer that is not finished declares no capability; one that cannot take a session has no method for it
    api = make(Taker(root) if taker else FakeAdapter(root), {"sessions.read"} if taker else {"sessions.write"})

    assert takers(api)["fake"] is False
    key = next(s["key"] for s in api.client.get("/api/sessions").json()["items"] if s["agent"] == "claude")
    plan = api.client.post("/api/plans/transfer", json={"session": key, "target": "fake:main"})
    assert plan.status_code >= 400
    assert plan.json()["code"] == "UNSUPPORTED"
