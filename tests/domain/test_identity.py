from pathlib import Path

import pytest
from pydantic import ValidationError

from tether.domain.identity import AGENT_NAMES, Profile, SessionRef, session_key


def test_session_key_is_stable_and_short() -> None:
    ref = SessionRef(agent="claude", profile_id="claude:~/.claude", native_id="0d04ac5e")
    assert ref.key == session_key("claude", "claude:~/.claude", "0d04ac5e")
    assert ref.key == "8fb6621ce1628a6c"  # fixed: changing it would orphan every index row and journal entry
    assert len(ref.key) == 16


def test_session_key_depends_on_every_part() -> None:
    base = session_key("claude", "p", "n")
    assert base != session_key("codex", "p", "n")
    assert base != session_key("claude", "q", "n")
    assert base != session_key("claude", "p", "m")


def test_models_are_frozen_and_refuse_unknown_fields() -> None:
    profile = Profile(id="codex:~/.codex", agent="codex", kind="config-dir", root=Path("/home/u/.codex"))
    with pytest.raises(ValidationError):
        profile.label = "Work"
    with pytest.raises(ValidationError):
        Profile(id="x", agent="codex", kind="config-dir", root=Path("/x"), colour="red")  # type: ignore[call-arg]


def test_plugin_agents_are_allowed() -> None:
    assert SessionRef(agent="zed", profile_id="zed:~/.zed", native_id="1").agent == "zed"


def test_every_built_in_agent_has_a_display_name() -> None:
    assert AGENT_NAMES["antigravity-cli"] == "Antigravity CLI"
    assert len(AGENT_NAMES) == 10
