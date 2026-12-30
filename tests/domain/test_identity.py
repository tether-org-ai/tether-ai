from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from tether.domain.identity import AGENT_NAMES, KnownAgent, Profile, SessionRef, account_titles, session_key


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
        profile.root = Path("/elsewhere")
    with pytest.raises(ValidationError):
        Profile(id="x", agent="codex", kind="config-dir", root=Path("/x"), colour="red")  # type: ignore[call-arg]


def test_plugin_agents_are_allowed() -> None:
    assert SessionRef(agent="zed", profile_id="zed:~/.zed", native_id="1").agent == "zed"


def test_every_built_in_agent_has_a_display_name() -> None:
    assert AGENT_NAMES["antigravity-cli"] == "Antigravity CLI"
    assert set(AGENT_NAMES) == set(get_args(KnownAgent))


def test_an_account_is_titled_with_its_own_name() -> None:
    titles = account_titles([("claude:~/.claude", "acct-1", "Yasser"), ("codex:~/.codex", "acct-2", "yasser messahli")])

    assert titles == {"claude:~/.claude": "Yasser", "codex:~/.codex": "yasser messahli"}


def test_the_profiles_of_one_account_share_the_title_of_the_one_that_knows_the_name() -> None:
    titles = account_titles(
        [
            ("claude:desktop/acct-1/org-1", "acct-1", None),
            ("claude:~/.claude", "acct-1", "Yasser"),
            ("claude:desktop/acct-1/org-2", "acct-1", None),
        ]
    )

    assert set(titles.values()) == {"Yasser"}
    assert len(titles) == 3


def test_an_account_with_no_name_is_numbered_one_number_for_all_its_profiles() -> None:
    titles = account_titles(
        [
            ("claude:desktop/bbb/org-1", "bbb", None),
            ("claude:desktop/bbb/org-2", "bbb", None),
            ("claude:desktop/aaa/org-1", "aaa", None),
            ("claude:~/.claude", "ccc", "Yasser"),
        ]
    )

    assert titles == {
        "claude:desktop/aaa/org-1": "Account1",
        "claude:desktop/bbb/org-1": "Account2",
        "claude:desktop/bbb/org-2": "Account2",
        "claude:~/.claude": "Yasser",
    }


def test_a_profile_with_no_account_at_all_is_numbered_by_itself() -> None:
    titles = account_titles([("claude:~/.claude-b", None, None), ("claude:~/.claude-a", None, None)])

    assert titles == {"claude:~/.claude-a": "Account1", "claude:~/.claude-b": "Account2"}


def test_a_blank_name_counts_as_no_name() -> None:
    assert account_titles([("claude:~/.claude", "acct-1", "  ")]) == {"claude:~/.claude": "Account1"}
