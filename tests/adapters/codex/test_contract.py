"""The shared adapter contract against the scrubbed Codex fixture, and what that fixture is known to hold."""

from collections.abc import Callable
from pathlib import Path

import pytest

from tether.adapters.base import AgentAdapter
from tether.adapters.codex.adapter import Adapter
from tether.adapters.sdk.contract import AdapterContract
from tether.domain.uir import TextBlock

FIXTURE = "codex/0.177.4"


class TestCodexHome(AdapterContract):
    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home(FIXTURE), env={})


def test_the_fixture_sessions_read_as_typed_prompts_and_replies(fixture_home: Callable[..., Path]) -> None:
    adapter = Adapter(home=fixture_home(FIXTURE), env={})
    (profile,) = adapter.detect()

    listed = list(adapter.list_sessions(profile))

    assert len(listed) == 2
    assert all(m.surfaces == ["cli"] and m.title and m.account_uuid for m in listed)
    for meta in listed:
        session = adapter.read_session(meta.ref)
        assert meta.message_count == len(session.messages) > 0
        assert session.messages[0].role == "user"
        typed = [b.text for m in session.messages for b in m.blocks if isinstance(b, TextBlock)]
        assert not any(text.startswith("<environment_context>") for text in typed)
        assert any(r.data["type"] == "session_meta" for r in session.passthrough)


def test_the_fixture_servers_and_skill_are_listed(fixture_home: Callable[..., Path]) -> None:
    adapter = Adapter(home=fixture_home(FIXTURE), env={})
    (profile,) = adapter.detect()

    assert {e.server.name: e.server.transport for e in adapter.read_mcp(profile)} == {
        "docs": "stdio",
        "tracker": "http",
    }
    assert [s.name for s in adapter.list_skills(profile)] == ["release-notes"]
