"""Listing Claude Code sessions: the scrubbed fixture, plus hand-built transcripts for the edge cases."""

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tether.adapters.claude.adapter import Adapter
from tether.adapters.claude.sessions import live_session_ids, prompt_text, recently_written
from tether.adapters.sdk.text import clean_title
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta

FIXTURE = "claude/2.1.339"
SID = "11111111-2222-3333-4444-555555555555"


def write_transcript(home: Path, records: list[dict[str, Any] | str], name: str = SID, folder: str = "-p") -> Path:
    path = home / ".claude" / "projects" / folder / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in records) + "\n")
    return path


def user(text: str, when: str = "2026-12-01T10:00:00Z", entrypoint: str = "cli", **more: Any) -> dict[str, Any]:
    return {
        "type": "user",
        "message": {"role": "user", "content": text},
        "timestamp": when,
        "entrypoint": entrypoint,
        "cwd": "/work/app",
        **more,
    }


def assistant(model: str = "claude-sonnet-5-5", when: str = "2026-12-01T10:01:00Z", **more: Any) -> dict[str, Any]:
    return {
        "type": "assistant",
        "message": {"role": "assistant", "model": model, "content": [{"type": "text", "text": "ok"}], **more},
        "timestamp": when,
        "entrypoint": "cli",
    }


def listed(home: Path) -> list[SessionMeta]:
    adapter = Adapter(home=home, env={}, platform="linux")
    profile = next(p for p in adapter.detect() if p.kind == "config-dir")
    return list(adapter.list_sessions(profile))


def test_the_fixture_lists_six_sessions_across_every_surface(fixture_home: Callable[..., Path]) -> None:
    metas = listed(fixture_home(FIXTURE))
    assert len(metas) == 6
    by_surface = sorted(tuple(m.surfaces) for m in metas)
    assert by_surface == [("cli",), ("desktop",), ("desktop",), ("desktop",), ("desktop", "cli"), ("vscode",)]
    for meta in metas:
        assert meta.title, "every fixture session has a title"
        assert meta.cwd is not None
        assert meta.message_count > 0
        assert meta.models
        assert not any(model.startswith("<") for model in meta.models)  # "<synthetic>" is not a model
        assert meta.updated_at >= meta.created_at
        assert meta.sources[0].role == "transcript"
        assert meta.size_bytes == meta.sources[0].path.stat().st_size


def test_a_session_continued_in_the_cli_started_in_desktop(fixture_home: Callable[..., Path]) -> None:
    continued = next(m for m in listed(fixture_home(FIXTURE)) if len(m.surfaces) == 2)
    assert continued.started_in == "desktop"
    assert continued.surfaces == ["desktop", "cli"]


def test_listing_is_stable_and_changes_only_when_a_file_changes(isolated_home: Path) -> None:
    path = write_transcript(isolated_home, [user("hello"), assistant()])
    first, again = listed(isolated_home), listed(isolated_home)
    assert [m.fingerprint for m in first] == [m.fingerprint for m in again]
    with path.open("a") as handle:
        handle.write(json.dumps(user("more", "2026-12-01T10:05:00Z")) + "\n")
    changed = listed(isolated_home)
    assert changed[0].fingerprint != first[0].fingerprint
    assert changed[0].message_count == first[0].message_count + 1


def test_counts_prompts_and_replies_but_not_tool_results_or_split_replies(isolated_home: Path) -> None:
    tool_result = {
        "type": "user",
        "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "x"}]},
        "timestamp": "2026-12-01T10:02:00Z",
    }
    write_transcript(
        isolated_home,
        [
            user("run it"),
            assistant(id="msg_1"),
            assistant(id="msg_1"),  # the same reply, written in two records
            tool_result,
            assistant(id="msg_2"),
            user("caveat", isMeta=True),
        ],
    )
    assert listed(isolated_home)[0].message_count == 3


def test_title_prefers_a_custom_title_then_the_ai_title_then_the_first_prompt(isolated_home: Path) -> None:
    write_transcript(isolated_home, [user("  fix   the\nlogin bug "), assistant()], name="a" * 8)
    write_transcript(isolated_home, [user("x"), {"type": "ai-title", "aiTitle": "AI title"}], name="b" * 8)
    write_transcript(
        isolated_home,
        [user("x"), {"type": "ai-title", "aiTitle": "AI title"}, {"type": "custom-title", "customTitle": "Mine"}],
        name="c" * 8,
    )
    titles = {m.ref.native_id: m.title for m in listed(isolated_home)}
    assert titles == {"a" * 8: "fix the login bug", "b" * 8: "AI title", "c" * 8: "Mine"}


def test_a_long_first_prompt_is_shortened() -> None:
    assert clean_title("word " * 60).endswith("…")
    assert len(clean_title("word " * 60)) <= 80


def test_a_relocated_session_reports_its_new_folder(isolated_home: Path) -> None:
    write_transcript(isolated_home, [user("hi"), {"type": "relocated", "relocatedCwd": "/moved/here"}])
    assert listed(isolated_home)[0].cwd == Path("/moved/here")


def test_a_half_written_last_line_and_stray_lines_do_not_break_listing(isolated_home: Path) -> None:
    write_transcript(isolated_home, [user("hello"), "not json at all", '{"type": "assistant", "message": {"mod'])
    metas = listed(isolated_home)
    assert len(metas) == 1
    assert metas[0].message_count == 1


def test_files_without_a_conversation_are_not_sessions(isolated_home: Path) -> None:
    write_transcript(isolated_home, [{"type": "last-prompt", "leafUuid": "x"}, {"type": "mode", "mode": "normal"}])
    write_transcript(isolated_home, [], name="empty")
    assert listed(isolated_home) == []


def test_sub_agent_transcripts_are_not_listed_as_sessions(isolated_home: Path) -> None:
    write_transcript(isolated_home, [user("hello")])
    nested = isolated_home / ".claude" / "projects" / "-p" / SID / "subagents" / "agent-1.jsonl"
    nested.parent.mkdir(parents=True)
    nested.write_text(json.dumps(user("sub task")) + "\n")
    assert [m.ref.native_id for m in listed(isolated_home)] == [SID]


def test_pseudo_models_are_left_out_and_surface_order_follows_first_use(isolated_home: Path) -> None:
    write_transcript(
        isolated_home,
        [
            user("a", entrypoint="claude-desktop"),
            assistant("<synthetic>"),
            assistant("claude-opus-5-5"),
            user("b", entrypoint="cli"),
            user("c", entrypoint="claude-desktop"),
            user("d", entrypoint="something-new"),
        ],
    )
    meta = listed(isolated_home)[0]
    assert meta.models == ["claude-opus-5-5"]
    assert meta.surfaces == ["desktop", "cli", "something-new"]


def test_prompt_text_ignores_tool_results_and_meta_messages() -> None:
    assert prompt_text({"message": {"content": "hi"}}) == "hi"
    assert (
        prompt_text({"message": {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}}) == "a\nb"
    )
    assert prompt_text({"message": {"content": [{"type": "tool_result"}]}}) is None
    assert prompt_text({"isMeta": True, "message": {"content": "hi"}}) is None


def test_a_session_with_a_running_process_is_live(isolated_home: Path) -> None:
    write_transcript(isolated_home, [user("hello")])
    sessions = isolated_home / ".claude" / "sessions"
    sessions.mkdir()
    (sessions / f"{os.getpid()}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": SID}))
    (sessions / "99999999.json").write_text(json.dumps({"pid": 99999999, "sessionId": "dead"}))  # no such process
    (sessions / "broken.json").write_text("{")
    (sessions / f"{os.getpid()}.abc.key").write_text("peer-token-never-read")
    assert live_session_ids(isolated_home / ".claude") == {SID}
    assert listed(isolated_home)[0].live is True
    adapter = Adapter(home=isolated_home, env={}, platform="linux")
    assert adapter.is_live(adapter.detect()[0]) is True


def test_a_transcript_written_seconds_ago_makes_the_profile_live(isolated_home: Path) -> None:
    path = write_transcript(isolated_home, [user("hello")])
    root = isolated_home / ".claude"
    assert recently_written(root) is True
    old = time.time() - 3600
    os.utime(path, (old, old))
    assert recently_written(root) is False
    adapter = Adapter(home=isolated_home, env={}, platform="linux")
    profile: Profile = adapter.detect()[0]
    assert adapter.is_live(profile) is False
    assert listed(isolated_home)[0].live is False


def test_an_unknown_surface_and_missing_timestamps_still_list(isolated_home: Path) -> None:
    record = {"type": "user", "message": {"role": "user", "content": "hello"}}
    write_transcript(isolated_home, [record])
    meta = listed(isolated_home)[0]
    assert meta.surfaces == []
    assert meta.started_in == "unknown"
    assert meta.created_at == meta.updated_at  # taken from the file's modification time


def owner(account: str, session: str = SID) -> dict[str, Any]:
    return {
        "type": "session-owner",
        "accountUuid": account,
        "organizationUuid": "org-1",
        "via": "login",
        "sessionId": session,
    }


def sign_in_the_cli(home: Path, account: str) -> None:
    (home / ".claude.json").write_text(
        json.dumps({"oauthAccount": {"accountUuid": account, "emailAddress": "cli@example.com"}})
    )


def test_the_session_owner_record_names_the_account_that_ran_the_session(isolated_home: Path) -> None:
    write_transcript(isolated_home, [owner("acct-other"), user("hello"), assistant()])
    sign_in_the_cli(isolated_home, "acct-cli")
    assert [m.account_uuid for m in listed(isolated_home)] == ["acct-other"]


def test_without_an_owner_record_no_account_is_claimed_and_the_profile_decides(isolated_home: Path) -> None:
    write_transcript(isolated_home, [user("hello"), assistant()])
    sign_in_the_cli(isolated_home, "acct-cli")
    assert [m.account_uuid for m in listed(isolated_home)] == [None]
