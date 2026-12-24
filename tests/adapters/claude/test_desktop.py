"""Claude Desktop pointers merged into the transcript store (ADR-10)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tether.adapters.claude.adapter import Adapter
from tether.adapters.claude.desktop import archived_ids, read_pointers, tombstones
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta

FIXTURE = "claude/2.1.339"
ACCOUNT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
OTHER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
ORG = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
SID = "11111111-2222-3333-4444-555555555555"
LOCAL = "22222222-3333-4444-5555-666666666666"


def transcript(home: Path, session_id: str = SID, title: str | None = None) -> Path:
    path = home / ".claude" / "projects" / "-p" / f"{session_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = [
        {
            "type": "user",
            "uuid": "u1",
            "message": {"role": "user", "content": "hello"},
            "timestamp": "2026-12-01T10:00:00Z",
            "entrypoint": "claude-desktop",
            "cwd": "/work",
        }
    ]
    if title:
        records.append({"type": "custom-title", "customTitle": title})
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
    return path


def pointer(
    home: Path, account: str = ACCOUNT, local: str = LOCAL, cli: str | None = SID, app: str = "Claude", **more: Any
) -> Path:
    folder = home / ".config" / app / "claude-code-sessions" / account / ORG
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"local_{local}.json"
    data: dict[str, Any] = {
        "sessionId": f"local_{local}",
        "cliSessionId": cli,
        "title": "Desktop title",
        "cwd": "/work",
        "createdAt": 1796119200000,
        "lastActivityAt": 1796122800000,
        "model": "claude-sonnet-5-5",
        "isArchived": False,
        **more,
    }
    path.write_text(json.dumps(data))
    return path


def profiles(home: Path) -> tuple[Adapter, Profile, dict[str, Profile]]:
    adapter = Adapter(home=home, env={}, platform="linux")
    found = adapter.detect()
    cli = next(p for p in found if p.kind == "config-dir")
    desktop = {p.account.account_uuid: p for p in found if p.kind == "desktop-account" and p.account}
    return adapter, cli, {str(k): v for k, v in desktop.items()}


def without_desktop(home: Path) -> tuple[Adapter, Profile]:
    adapter = Adapter(home=home, env={}, platform="linux")
    return adapter, next(p for p in adapter.detect() if p.kind == "config-dir")


def test_a_pointer_adds_its_title_account_and_file_to_the_transcript_session(isolated_home: Path) -> None:
    transcript(isolated_home)
    pointer(isolated_home)
    adapter, cli, desktop = profiles(isolated_home)
    [meta] = adapter.list_sessions(cli)
    assert meta.title == "Desktop title"
    assert meta.listed_in == [desktop[ACCOUNT].id]
    assert [s.role for s in meta.sources] == ["transcript", "pointer"]
    [from_desktop] = adapter.list_sessions(desktop[ACCOUNT])
    assert from_desktop.ref.native_id == SID
    assert from_desktop.ref.profile_id == desktop[ACCOUNT].id
    assert from_desktop.account_uuid == ACCOUNT
    assert from_desktop.key != meta.key, "one session per profile; the index joins them by transcript"


def test_a_custom_title_in_the_transcript_beats_the_desktop_title(isolated_home: Path) -> None:
    transcript(isolated_home, title="Renamed in the CLI")
    pointer(isolated_home)
    adapter, cli, _ = profiles(isolated_home)
    assert next(adapter.list_sessions(cli)).title == "Renamed in the CLI"


def test_two_accounts_can_list_the_same_session(isolated_home: Path) -> None:
    transcript(isolated_home)
    pointer(isolated_home, ACCOUNT)
    pointer(isolated_home, OTHER, local="33333333-4444-5555-6666-777777777777", title="Other title")
    adapter, cli, desktop = profiles(isolated_home)
    [meta] = adapter.list_sessions(cli)
    assert sorted(meta.listed_in) == sorted(p.id for p in desktop.values())
    assert [len(list(adapter.list_sessions(p))) for p in desktop.values()] == [1, 1]


PRIOR = "99999999-8888-7777-6666-555555555555"
SECOND = "44444444-5555-6666-7777-888888888888"


def test_an_earlier_part_of_a_desktop_session_is_no_session_of_its_own(isolated_home: Path) -> None:
    transcript(isolated_home, PRIOR)
    transcript(isolated_home)
    pointer(isolated_home, priorCliSessionIds=[PRIOR])
    adapter, cli, desktop = profiles(isolated_home)

    for profile in (cli, desktop[ACCOUNT]):
        [meta] = adapter.list_sessions(profile)
        assert meta.ref.native_id == SID
        assert [(s.role, s.path.stem) for s in meta.sources if s.role != "pointer"] == [
            ("transcript", SID),
            ("earlier", PRIOR),
        ]


def test_the_newest_part_left_stands_for_a_session_whose_active_one_is_gone(isolated_home: Path) -> None:
    for name in (PRIOR, SECOND):
        transcript(isolated_home, name)
    path = pointer(isolated_home, priorCliSessionIds=[PRIOR, SECOND])
    adapter, cli, desktop = profiles(isolated_home)

    for profile in (cli, desktop[ACCOUNT]):
        [meta] = adapter.list_sessions(profile)
        assert meta.ref.native_id == SECOND, "Desktop adds the part it leaves at the end"
        assert meta.listed_in == [desktop[ACCOUNT].id], "Desktop still lists it"
        assert [(s.role, s.path.stem) for s in meta.sources] == [
            ("transcript", SECOND),
            ("pointer", path.stem),
            ("earlier", PRIOR),
        ]


def test_an_earlier_part_stays_listed_while_the_active_one_holds_no_conversation(isolated_home: Path) -> None:
    transcript(isolated_home, PRIOR)
    transcript(isolated_home).write_text('{"type":"mode"}\n')
    pointer(isolated_home, priorCliSessionIds=[PRIOR])
    adapter, cli, _ = profiles(isolated_home)

    assert [m.ref.native_id for m in adapter.list_sessions(cli)] == [PRIOR]


def test_a_part_that_another_desktop_session_still_runs_on_is_a_session(isolated_home: Path) -> None:
    transcript(isolated_home, PRIOR)
    transcript(isolated_home)
    first = pointer(isolated_home, priorCliSessionIds=[PRIOR])
    second = pointer(isolated_home, local="33333333-4444-5555-6666-777777777777", cli=PRIOR)
    adapter, cli, _ = profiles(isolated_home)

    listed = {m.ref.native_id: m for m in adapter.list_sessions(cli)}

    assert set(listed) == {SID, PRIOR}
    assert [s.path for s in listed[SID].sources if s.role != "transcript"] == [first]
    assert [s.path for s in listed[PRIOR].sources if s.role != "transcript"] == [second]


def test_a_part_that_two_sessions_share_belongs_to_neither_so_deleting_one_keeps_it(isolated_home: Path) -> None:
    for name in (PRIOR, SID, SECOND):
        transcript(isolated_home, name)
    pointer(isolated_home, priorCliSessionIds=[PRIOR])
    pointer(isolated_home, local="33333333-4444-5555-6666-777777777777", cli=SECOND, priorCliSessionIds=[PRIOR])
    adapter, cli, _ = profiles(isolated_home)

    listed = list(adapter.list_sessions(cli))

    assert {m.ref.native_id for m in listed} == {SID, SECOND}
    assert not [s for m in listed for s in m.sources if s.role == "earlier"]


def test_deleting_a_desktop_session_takes_its_earlier_parts_and_their_side_folders(isolated_home: Path) -> None:
    old, active = transcript(isolated_home, PRIOR), transcript(isolated_home)
    (old.with_suffix("") / "subagents").mkdir(parents=True)
    path = pointer(isolated_home, priorCliSessionIds=[PRIOR])
    adapter, cli, _ = profiles(isolated_home)
    [meta] = adapter.list_sessions(cli)

    assert {a.path for a in adapter.plan_delete(meta)} == {active, path, old, old.with_suffix("")}


def test_an_earlier_part_that_appears_or_goes_changes_the_listing_fingerprint(isolated_home: Path) -> None:
    old = transcript(isolated_home, PRIOR)
    transcript(isolated_home)
    pointer(isolated_home, priorCliSessionIds=[PRIOR])
    adapter, cli, _ = profiles(isolated_home)
    before = next(adapter.list_sessions(cli)).fingerprint
    old.unlink()

    assert next(adapter.list_sessions(cli)).fingerprint != before


def test_forking_a_desktop_session_adds_the_fork_to_every_account_that_lists_it(isolated_home: Path) -> None:
    original = transcript(isolated_home)
    first = pointer(isolated_home, effort="high", cwd="/work/tree", priorCliSessionIds=[PRIOR], isArchived=True)
    second = pointer(isolated_home, OTHER, local="33333333-4444-5555-6666-777777777777")
    before = first.read_bytes()
    adapter, cli, _ = profiles(isolated_home)
    [meta] = adapter.list_sessions(cli)

    draft = adapter.plan_fork(meta, SECOND, set(), set(), "Hello (fork)")

    body, *entries = draft.actions
    assert body.path == original.with_name(f"{SECOND}.jsonl")
    assert {a.path.parent for a in entries} == {first.parent, second.parent}
    assert {a.kind for a in draft.actions} == {"create"}
    for entry in entries:
        data = json.loads(entry.content or b"")
        assert entry.path.name == f"{data['sessionId']}.json"
        assert (data["cliSessionId"], data["title"]) == (SECOND, "Hello (fork)")
        assert (data["isArchived"], data["priorCliSessionIds"]) == (False, [])
        assert data["model"] == "claude-sonnet-5-5"
    in_first = next(json.loads(a.content or b"") for a in entries if a.path.parent == first.parent)
    assert (in_first["effort"], in_first["cwd"]) == ("high", "/work/tree"), "it opens where the original does"
    assert first.read_bytes() == before
    assert any("restart" in note for note in draft.notes)


def test_forking_a_session_desktop_does_not_list_writes_only_the_transcript(isolated_home: Path) -> None:
    transcript(isolated_home)
    adapter, cli = without_desktop(isolated_home)
    [meta] = adapter.list_sessions(cli)

    draft = adapter.plan_fork(meta, SECOND, set(), set(), None)

    assert [a.path.suffix for a in draft.actions] == [".jsonl"]


def test_archived_sessions_come_from_the_pointer_or_the_archive_index(isolated_home: Path) -> None:
    transcript(isolated_home)
    second = "44444444-5555-6666-7777-888888888888"
    transcript(isolated_home, second)
    path = pointer(isolated_home, isArchived=True)
    pointer(isolated_home, local="55555555-6666-7777-8888-999999999999", cli=second)
    archive = {"v": 1, "archived": ["local_55555555-6666-7777-8888-999999999999"]}
    (path.parent / "archived-sessions.idx").write_text(json.dumps(archive))
    adapter, _, desktop = profiles(isolated_home)
    assert {m.ref.native_id: m.archived for m in adapter.list_sessions(desktop[ACCOUNT])} == {SID: True, second: True}


def test_a_deleted_desktop_session_is_hidden_in_that_account(isolated_home: Path) -> None:
    transcript(isolated_home)
    path = pointer(isolated_home)
    (path.parent / f"deleted_{LOCAL}").write_text("1796631077952")
    adapter, cli, desktop = profiles(isolated_home)
    assert list(adapter.list_sessions(desktop[ACCOUNT])) == []
    [meta] = adapter.list_sessions(cli)
    assert meta.listed_in == [], "the transcript remains: the CLI can still resume it"
    assert tombstones(path.parent) == {f"local_{LOCAL}"}


def test_a_pointer_whose_transcript_is_missing_is_not_listed(isolated_home: Path) -> None:
    (isolated_home / ".claude" / "projects").mkdir(parents=True)
    pointer(isolated_home, cli="00000000-0000-4000-8000-000000000000")
    pointer(isolated_home, local="66666666-7777-8888-9999-000000000000", cli=None)
    adapter, _, desktop = profiles(isolated_home)
    assert list(adapter.list_sessions(desktop[ACCOUNT])) == []


def test_unreadable_pointers_and_indexes_are_ignored(isolated_home: Path) -> None:
    path = pointer(isolated_home)
    (path.parent / "local_broken.json").write_text("{")
    (path.parent / "local_list.json").write_text("[1]")
    (path.parent / "archived-sessions.idx").write_text("nonsense")
    assert [p.local_id for p in read_pointers(path.parent, "p")] == [f"local_{LOCAL}"]
    assert archived_ids(path.parent) == set()


def test_changing_a_pointer_changes_the_listing_fingerprint(isolated_home: Path) -> None:
    transcript(isolated_home)
    path = pointer(isolated_home)
    adapter, cli, _ = profiles(isolated_home)
    before = next(adapter.list_sessions(cli)).fingerprint
    path.write_text(json.dumps({**json.loads(path.read_text()), "title": "Renamed"}))
    assert next(adapter.list_sessions(cli)).fingerprint != before


def test_the_fixture_merges_pointers_into_its_transcripts(fixture_home: Callable[..., Path]) -> None:
    home = fixture_home(FIXTURE)
    adapter = Adapter(home=home, env={}, platform="linux")
    profiles_found = adapter.detect()
    cli = profiles_found[0]
    listed: list[SessionMeta] = list(adapter.list_sessions(cli))
    in_desktop = [m for m in listed if m.listed_in]
    assert len(in_desktop) == 4
    assert sum(m.archived for m in listed) == 1
    for desktop in (p for p in profiles_found if p.kind == "desktop-account"):
        for meta in adapter.list_sessions(desktop):
            assert meta.listed_in == [desktop.id]
            assert adapter.read_session(meta.ref).account == desktop.account


def test_a_copy_names_new_ids_for_every_transcript_the_pointer_covers(tmp_path: Path) -> None:
    import json

    from tether.adapters.claude.accounts import copy_actions

    store, account, target = tmp_path / "projects" / "p", tmp_path / "a", tmp_path / "b"
    store.mkdir(parents=True)
    account.mkdir()
    target.mkdir()
    for name in ("cur", "old"):
        (store / f"{name}.jsonl").write_text(json.dumps({"type": "user", "sessionId": name, "uuid": name}) + "\n")
    pointer = account / "local_x.json"
    pointer.write_text(
        json.dumps(
            {
                "sessionId": "local_x",
                "cliSessionId": "cur",
                "priorCliSessionIds": ["old"],
                "lastAssistantCliSessionId": "cur",
                "prs": [1],
                "title": "t",
            }
        )
    )

    draft = copy_actions(pointer, target, {"cur": store / "cur.jsonl", "old": store / "old.jsonl"})

    made = json.loads(next(a.content or b"" for a in draft.actions if a.path.suffix == ".json"))
    assert made["sessionId"] == draft.new_local_id != "local_x"
    assert made["cliSessionId"] == draft.new_cli_id not in {"cur", "old"}
    assert made["lastAssistantCliSessionId"] == draft.new_cli_id
    assert made["priorCliSessionIds"][0] not in {"cur", "old"}
    assert "prs" not in made
    assert made["title"] == "t"
    transcripts = [a for a in draft.actions if a.path.suffix == ".jsonl"]
    assert {json.loads(a.content or b"")["sessionId"] for a in transcripts} == {
        made["cliSessionId"],
        made["priorCliSessionIds"][0],
    }


def test_a_session_of_the_third_party_mode_is_listed_in_that_account(isolated_home: Path) -> None:
    transcript(isolated_home)
    pointer(isolated_home, app="Claude-3p")
    adapter, cli, desktop = profiles(isolated_home)

    [meta] = adapter.list_sessions(cli)

    assert meta.listed_in == [desktop[ACCOUNT].id]
    assert [m.ref.native_id for m in adapter.list_sessions(desktop[ACCOUNT])] == [SID]


def test_a_pointer_is_parsed_again_only_when_its_file_changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pointer = tmp_path / "local_a.json"
    pointer.write_text(json.dumps({"cliSessionId": "one", "title": "First"}))
    parsed: list[str] = []
    loads = json.loads

    def counted(text: str) -> Any:
        parsed.append(text)
        return loads(text)

    monkeypatch.setattr("tether.adapters.claude.desktop.json.loads", counted)

    assert [p.title for p in read_pointers(tmp_path, "p")] == ["First"]
    assert [p.archived for p in read_pointers(tmp_path, "p")] == [False]
    assert len(parsed) == 1

    pointer.write_text(json.dumps({"cliSessionId": "one", "title": "Renamed"}))
    assert [p.title for p in read_pointers(tmp_path, "p")] == ["Renamed"]
    (tmp_path / "archived-sessions.idx").write_text(json.dumps({"archived": ["local_a"]}))
    assert [p.archived for p in read_pointers(tmp_path, "p")] == [True], "the archive index is looked at every time"
