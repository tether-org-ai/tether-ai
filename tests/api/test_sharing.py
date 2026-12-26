"""Share a session as a package (FR-SHR-01, FR-SHR-02, FR-SHR-07, AC-14)."""

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.engine.test_snapshot import tree

PLANTED = "sk-ant-api03-PLANTEDKEY0123456789abcdefABCDEF"  # gitleaks:allow


def a_session(api: Api) -> str:
    items = api.client.get("/api/sessions").json()["items"]
    return str(next(i for i in items if i["title"])["key"])


def plant(api: Api, key: str) -> None:
    """Put a secret into the session's transcript, as if the person had pasted it."""
    with api.services.index() as conn:
        row = conn.execute("SELECT native_id, profile_id FROM sessions WHERE key = ?", (key,)).fetchone()
    transcript = next(api.home.rglob(f"{row['native_id']}.jsonl"))
    record = {
        "type": "user",
        "uuid": "planted-1",
        "parentUuid": None,
        "sessionId": row["native_id"],
        "timestamp": "2026-12-01T10:00:00Z",
        "message": {"role": "user", "content": f"my key is {PLANTED} please use it"},
    }
    with transcript.open("a") as handle:
        handle.write(json.dumps(record) + "\n")


def test_typed_text_is_counted_and_then_is_nowhere_in_the_package(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    key = a_session(api)
    plant(api, key)
    before = tree(api.home)

    found = api.client.post(f"/api/sessions/{key}/share/find", json={"texts": [PLANTED, "not in there"]})

    assert found.status_code == 200, found.text
    assert found.json() == {
        "found": [{"conversation": 1, "records": 1, "left": 0}, {"conversation": 0, "records": 0, "left": 0}]
    }

    package = api.client.post(
        f"/api/sessions/{key}/share", json={"hide_texts": [PLANTED, "not in there"], "shared_by": "Dana"}
    )
    assert package.status_code == 200, package.text
    with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
        assert archive.namelist()[0] == "manifest.json"
        for name in archive.namelist():
            assert PLANTED.encode() not in archive.read(name)
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["shared_by"] == "Dana"
        assert manifest["redactions"] == 1, "a text that was not found hides nothing"
        for name, digest in manifest["files"].items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == digest
        assert "my key is [hidden by sharer] please use it" in archive.read("session.uir.json").decode()
    assert tree(api.home) == before


def test_the_name_of_the_file_does_not_say_what_is_hidden_in_it(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    key = a_session(api)
    title = str(api.client.get(f"/api/sessions/{key}").json()["title"])
    word = max(title.split(), key=len)
    assert word.lower() in api.client.post(f"/api/sessions/{key}/share", json={}).headers["content-disposition"]

    hidden = api.client.post(f"/api/sessions/{key}/share", json={"hide_texts": [word]})

    name = hidden.headers["content-disposition"]
    assert word.lower() not in name
    assert "hidden-by-sharer" in name
    assert name.endswith(f"-{key[:6]}.tether\"")


def test_nothing_is_guessed_and_nothing_is_hidden_unless_it_is_asked_for(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    key = a_session(api)
    plant(api, key)

    assert "hits" not in api.client.get(f"/api/sessions/{key}/share/check").json()
    package = api.client.post(f"/api/sessions/{key}/share", json={})

    with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
        assert PLANTED in archive.read("session.uir.json").decode()


def test_a_page_of_an_older_version_cannot_share_with_what_it_meant_to_hide_left_in(api_over_fixtures: Api) -> None:
    """It sends the ids of the values it listed as `hide`. Read as nothing to hide, they would all be in the file."""
    key = a_session(api_over_fixtures)
    answer = api_over_fixtures.client.post(f"/api/sessions/{key}/share", json={"hide": ["0123456789ab"]})
    assert answer.status_code == 422


@pytest.mark.parametrize("texts", [[], ["ab"], ["  ab  "], ["x" * 10_001], ["abc"] * 201])
def test_text_to_find_has_a_sensible_size_and_is_not_repeated_in_the_answer(api_over_fixtures: Api, texts: Any) -> None:
    key = a_session(api_over_fixtures)
    answer = api_over_fixtures.client.post(f"/api/sessions/{key}/share/find", json={"texts": texts})
    assert answer.status_code == 422
    assert not any(t and t in answer.text for t in texts if len(t) > 4)


def test_an_unknown_session_is_not_found(api_over_fixtures: Api) -> None:
    assert api_over_fixtures.client.get("/api/sessions/nope/share/check").status_code == 404
    assert api_over_fixtures.client.post("/api/sessions/nope/share", json={}).status_code == 404
    found = api_over_fixtures.client.post("/api/sessions/nope/share/find", json={"texts": ["abc"]})
    assert found.status_code == 404


@pytest.mark.parametrize(
    ("url", "key", "clean"),
    [
        (
            "https://user:tok@github.com/Acme/Billing-API.git",
            "github.com/Acme/Billing-API",
            "https://github.com/Acme/Billing-API.git",
        ),
        ("git@github.com:acme/billing-api.git", "github.com/acme/billing-api", "git@github.com:acme/billing-api.git"),
        (
            "ssh://git@GitHub.com:22/acme/billing-api",
            "github.com/acme/billing-api",
            "ssh://git@GitHub.com:22/acme/billing-api",
        ),
        ("ghp_abcdefghijklmnopqrstuvwxyz0123@github.com:acme/x.git", "github.com/acme/x", "github.com:acme/x.git"),
    ],
)
def test_remotes_are_normalised_and_lose_their_credentials(url: str, key: str, clean: str) -> None:
    from tether.services.sharing import remote_key, strip_credentials

    assert remote_key(url) == key
    assert strip_credentials(url) == clean
    assert "tok@" not in strip_credentials(url)


def test_repo_info_reads_a_repository_and_changes_nothing(tmp_path: Path) -> None:
    import subprocess

    from tether.services.sharing import repo_info

    repo = tmp_path / "work"
    repo.mkdir()

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)  # noqa: S603, S607

    git("init", "-q", "-b", "main")
    git("config", "user.email", "a@b.c")
    git("config", "user.name", "Dana")
    git("remote", "add", "origin", "https://x:secret@github.com/acme/billing-api.git")
    (repo / "a.txt").write_text("a")
    git("add", "a.txt")
    git("commit", "-q", "-m", "first")
    (repo / "b.txt").write_text("b")

    info = repo_info(repo)

    assert info is not None
    assert (info.remote_key, info.branch, info.dirty) == ("github.com/acme/billing-api", "main", True)
    assert "secret" not in info.remote_url
    assert len(info.commit) == 40
    assert repo_info(tmp_path) is None


def test_a_path_in_a_session_cannot_pull_in_a_file_that_is_not_a_picture(tmp_path: Path) -> None:
    from tether.domain.uir import Block, ImageBlock, UIRMessage, UIRSession, UIRSource
    from tether.services.sharing import build_package, media_paths

    secret = tmp_path / "notes.txt"
    secret.write_text("password hunter2")
    credentials = tmp_path / ".credentials.json"
    credentials.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 20)
    link = tmp_path / "pretty.png"
    link.symlink_to(secret)
    picture = tmp_path / "ok.png"
    picture.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 20)
    now = datetime(2026, 12, 18, tzinfo=UTC)
    blocks: list[Block] = [
        ImageBlock(media_type="image/png", path=str(p)) for p in (secret, credentials, link, picture)
    ]
    session = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        created_at=now,
        updated_at=now,
        messages=[UIRMessage(id="m", role="user", blocks=blocks)],
    )

    assert media_paths(session) == [str(picture.resolve())]
    package = build_package(session, shared_by="Dana", now=now)
    with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
        assert len([n for n in archive.namelist() if n.startswith("media/")]) == 1
        assert b"hunter2" not in b"".join(archive.read(n) for n in archive.namelist())


def test_text_that_only_the_agents_own_record_holds_is_found_and_hidden() -> None:
    from tether.domain.uir import RawRecord, TextBlock, UIRMessage, UIRSession, UIRSource
    from tether.services.sharing import build_package, count_texts

    now = datetime(2026, 12, 18, tzinfo=UTC)
    record = RawRecord(format="claude-jsonl", data={"toolUseResult": {"stdout": f"TOKEN={PLANTED}"}})
    session = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        title=f"about {PLANTED}",
        created_at=now,
        updated_at=now,
        messages=[UIRMessage(id="m", role="user", blocks=[TextBlock(text="hi")], native=record)],
        passthrough=[RawRecord(format="claude-jsonl", data={"env": {"X": PLANTED}})],
    )

    (count,) = count_texts(session, [PLANTED])
    package = build_package(session, shared_by="Dana", hide=[PLANTED], now=now)

    assert (count.conversation, count.records) == (1, 2), "the title, and the two records"
    with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
        assert PLANTED.encode() not in b"".join(archive.read(n) for n in archive.namelist())


def _packed(session: Any, hide: list[str]) -> dict[str, Any]:
    from tether.services.sharing import build_package

    content = build_package(session, shared_by="Dana", hide=hide).content
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        document = json.loads(archive.read("session.uir.json"))
    assert isinstance(document, dict)
    return document


def test_hiding_never_changes_what_holds_a_codex_session_together() -> None:
    """Whatever is hidden, the links stay, and the person is told how often the text is one of them."""
    from tether.domain.uir import (
        RawRecord,
        TextBlock,
        ToolCallBlock,
        ToolResultBlock,
        UIRMessage,
        UIRSession,
        UIRSource,
    )
    from tether.services.sharing import count_texts

    now = datetime(2026, 12, 26, tzinfo=UTC)
    asked, called, gave, call_id = (f"new_{n}Zk3pQ9vX2mR7tLw4Yb8NcH5sJd6FgA1e" for n in range(4))

    def record(ident: str, line: int, **payload: Any) -> RawRecord:
        data = {"type": "response_item", "payload": {"id": ident, **payload}}
        return RawRecord(format="codex-rollout", data=data, line=line)

    call = {"type": "custom_tool_call", "call_id": call_id, "input": f"use {PLANTED}"}
    item = {"type": "item_completed", "item": {"type": "CommandExecution", "id": called, "command": [PLANTED]}}
    session = UIRSession(
        id="k",
        source=UIRSource(agent="codex", native_id="n"),
        title=f"about {PLANTED}",
        cwd=f"/work/{PLANTED}",
        created_at=now,
        updated_at=now,
        messages=[
            UIRMessage(id=asked, role="user", blocks=[TextBlock(text=f"{asked} and {PLANTED}")]),
            UIRMessage(
                id=called,
                parent_id=asked,
                role="assistant",
                blocks=[ToolCallBlock(call_id=call_id, name="x", input={"id": PLANTED, "call_id": PLANTED})],
                native=record(called, 2, **call),
            ),
            UIRMessage(
                id=gave,
                parent_id=called,
                role="tool",
                blocks=[ToolResultBlock(call_id=call_id, output=PLANTED)],
                native=record(gave, 3, type="custom_tool_call_output", call_id=call_id, output=PLANTED),
            ),
        ],
        passthrough=[RawRecord(format="codex-rollout", data={"type": "event_msg", "payload": item}, line=4)],
    )
    counts = count_texts(session, [asked, PLANTED])

    document = _packed(session, [asked, called, gave, call_id, PLANTED])

    assert (counts[0].conversation, counts[0].left) == (1, 2), "its own id, and the link of the next message to it"
    assert counts[1].left == 0
    messages = document["messages"]
    assert [(m["id"], m["parent_id"]) for m in messages] == [(asked, None), (called, asked), (gave, called)]
    assert [m["blocks"][0]["call_id"] for m in messages[1:]] == [call_id, call_id]
    natives = [m["native"]["data"]["payload"] for m in messages[1:]]
    assert [(p["id"], p["call_id"]) for p in natives] == [(called, call_id), (gave, call_id)]
    assert document["passthrough"][0]["data"]["payload"]["item"]["id"] == called
    assert messages[0]["blocks"][0]["text"] == "[hidden by sharer] and [hidden by sharer]"
    assert messages[1]["blocks"][0]["input"] == {"id": "[hidden by sharer]", "call_id": "[hidden by sharer]"}
    assert PLANTED not in json.dumps(document)


def test_hiding_a_plain_word_leaves_the_fields_a_claude_session_is_rebuilt_from() -> None:
    """Someone may hide the word `assistant`, and it is also the role of half the session."""
    from tether.adapters.claude.importer import rebuild
    from tether.domain.uir import RawRecord, TextBlock, UIRMessage, UIRSession, UIRSource

    now = datetime(2026, 12, 26, tzinfo=UTC)
    first, second = "3f7e2c2c-169d-4b1a-9c0e-8d5f2a1b6c47", "4a8f3d3d-27ae-4c2b-8d1f-9e6a3b2c7d58"
    text = f'why does <Tab key="assistant"> fail? The log says session_key={first}'

    def message(line: int, role: Any, ident: str, parent: str | None, said: str) -> UIRMessage:
        body = {"role": role, "content": [{"type": "text", "text": said}]}
        data = {"type": role, "uuid": ident, "parentUuid": parent, "message": body}
        native = RawRecord(format="claude-jsonl", data=data, line=line)
        return UIRMessage(id=ident, parent_id=parent, role=role, blocks=[TextBlock(text=said)], native=native)

    session = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        created_at=now,
        updated_at=now,
        messages=[message(1, "user", first, None, text), message(2, "assistant", second, first, "Rename it.")],
    )

    opened = UIRSession.model_validate(_packed(session, [first, "assistant"]))

    assert [(m.id, m.parent_id, m.role) for m in opened.messages] == [
        (first, None, "user"),
        (second, first, "assistant"),
    ]
    written = [json.loads(line) for line in rebuild(opened, "new", None).content.splitlines()][:2]
    assert [(d["type"], d["uuid"], d["parentUuid"]) for d in written] == [
        ("user", first, None),
        ("assistant", second, first),
    ]


def test_a_package_that_would_lose_messages_is_not_made(monkeypatch: pytest.MonkeyPatch) -> None:
    """Should hiding ever change the links again, the person who shares is told, not the one who receives it."""
    from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource
    from tether.services import sharing
    from tether.services.packages import PackageError

    now = datetime(2026, 12, 26, tzinfo=UTC)
    ids = ["first-message", "second-message", "third-message"]
    messages = [
        UIRMessage(id=ident, parent_id=parent, role="user", blocks=[TextBlock(text="x")])
        for ident, parent in zip(ids, [None, *ids], strict=False)
    ]
    session = UIRSession(
        id="k", source=UIRSource(agent="codex", native_id="n"), created_at=now, updated_at=now, messages=messages
    )
    assert len(_packed(session, ids)["messages"]) == 3

    monkeypatch.setattr(sharing, "_KEPT_IN_SESSION", {})
    with pytest.raises(PackageError, match="links between its messages"):
        _packed(session, ids)
    with pytest.raises(PackageError, match="links between its messages"):
        _packed(session, ["first-message"])  # one id, the same in both places: no message lost, and still not an id
    with pytest.raises(PackageError, match="nobody could open"):
        _packed(session, ["user"])


def test_a_session_whose_messages_share_an_id_is_refused_with_the_reason(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    key = a_session(api)
    plant(api, key)
    plant(api, key)  # the same record twice, under the same id

    refused = api.client.post(f"/api/sessions/{key}/share", json={"shared_by": "Dana"})

    assert (refused.status_code, refused.json()["code"]) == (422, "PACKAGE_INVALID")
    assert "cannot be shared" in refused.json()["detail"]
    assert PLANTED not in refused.text


def test_a_package_does_not_say_whose_account_the_session_ran_in() -> None:
    from tether.domain.identity import AccountInfo
    from tether.domain.uir import RawRecord, TextBlock, UIRMessage, UIRSession, UIRSource
    from tether.services.sharing import build_package

    now = datetime(2026, 12, 20, tzinfo=UTC)
    session = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        account=AccountInfo(email="me@example.test", org_name="me@example.test's Organization"),
        created_at=now,
        updated_at=now,
        messages=[UIRMessage(id="1", role="user", blocks=[TextBlock(text="write to boss@example.test")])],
        passthrough=[
            RawRecord(format="claude-jsonl", data={"attachment": {"context": {"userEmail": "other@example.test"}}}),
            RawRecord(format="claude-jsonl", data={"rendered": "I am other@example.test, or me@example.test"}),
        ],
    )

    content = build_package(session, shared_by="Dana").content

    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        document = archive.read("session.uir.json").decode()
    assert json.loads(document)["account"] is None
    assert "me@example.test" not in document
    assert "other@example.test" not in document
    assert "boss@example.test" in document, "what was said in the conversation is kept"


def test_a_package_has_no_account_ids_from_the_agents_own_records() -> None:
    from tether.domain.uir import RawRecord, TextBlock, UIRMessage, UIRSession, UIRSource
    from tether.services.sharing import build_package

    now = datetime(2026, 12, 20, tzinfo=UTC)
    user, org = "user-skAAAAAAAAAAAAAAAAAA", "11111111-2222-4333-8444-555555555555"
    meta = {"type": "session_meta", "payload": {"id": "n", "creator_user_id": user, "creator_account_id": org}}
    said = {"type": "user", "accountUuid": org, "message": {"content": "mail me@example.test"}}
    session = UIRSession(
        id="k",
        source=UIRSource(agent="codex", native_id="n"),
        created_at=now,
        updated_at=now,
        messages=[
            UIRMessage(
                id="1",
                role="user",
                blocks=[TextBlock(text="mail me@example.test")],
                native=RawRecord(format="claude-jsonl", data=said),
            )
        ],
        passthrough=[
            RawRecord(format="codex-rollout", data=meta),
            RawRecord(format="codex-rollout", data={"cwd": "/w/me", "owner": {"ownerOrganizationUuid": org}}),
        ],
    )

    with zipfile.ZipFile(io.BytesIO(build_package(session, shared_by="Dana").content)) as archive:
        document = json.loads(archive.read("session.uir.json"))

    text = json.dumps(document)
    assert user not in text
    assert org not in text
    assert document["passthrough"][0]["data"]["payload"] == {"id": "n"}
    assert document["messages"][0]["native"]["data"] == {"type": "user", "message": {"content": "mail me@example.test"}}


def test_an_address_in_a_sentence_and_an_id_outside_a_folder_name_are_hidden_too() -> None:
    """Claude Code writes `userEmail` as a sentence and repeats it in what it sent to the API."""
    from tether.domain.uir import RawRecord, UIRSession, UIRSource
    from tether.services.sharing import build_package

    now = datetime(2026, 12, 20, tzinfo=UTC)
    org = "11111111-2222-4333-8444-555555555555"
    sentence = "The user's email address is me.too@mail.example.test. Use it only for attribution."
    records: list[dict[str, Any]] = [
        {"attachment": {"context": {"userEmail": sentence}, "organizationUuid": org}},
        {"rendered": [{"content": f"# userEmail\n{sentence}"}]},
        {"note": f"org {org}", org: 1, "cwd": f"/home/u/workspaces/{org}/dir"},
    ]
    session = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        created_at=now,
        updated_at=now,
        passthrough=[RawRecord(format="claude-jsonl", data=r) for r in records],
    )

    with zipfile.ZipFile(io.BytesIO(build_package(session, shared_by="Dana").content)) as archive:
        document = archive.read("session.uir.json").decode()

    assert "me.too" not in document
    assert document.count(org) == 1, "only in the folder name"
    assert json.loads(document)["passthrough"][2]["data"]["cwd"] == f"/home/u/workspaces/{org}/dir"


def test_ids_joined_to_other_words_and_unusual_addresses_are_hidden() -> None:
    from tether.services.sharing import _without_account

    org = "11111111-2222-4333-8444-555555555555"
    folder = f"/home/u/My Work/{org}/dir"
    records = [
        {"organizationUuid": org, "userEmail": "The user's email address is o'brien@example.test."},
        {"user_id": f"user_ab_account_{org}_session_1", "url": f"https://x.test/{org}/a", "cwd": folder},
        {"text": f"cd /home/u/{org}/dir && id={org} for o'brien@example.test and root@localhost"},
    ]
    document = {"account": {"email": "root@localhost"}, "messages": [], "passthrough": records}

    first, second, third = _without_account(document)["passthrough"]

    assert first == {}
    assert org not in second["user_id"] + second["url"]
    assert second["cwd"] == folder
    hidden = "[hidden by sharer]"
    assert third["text"] == f"cd /home/u/{org}/dir && id={hidden} for {hidden} and {hidden}"


def test_the_check_still_answers_when_the_user_id_has_no_name(
    api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A container runs as the host's user id, which its passwd file does not know: getpass raises KeyError."""
    import getpass

    def unknown() -> str:
        raise KeyError("getpwuid(): uid not found: 4242")

    monkeypatch.setattr(getpass, "getuser", unknown)
    api = api_over_fixtures

    check = api.client.get(f"/api/sessions/{a_session(api)}/share/check")

    assert check.status_code == 200, check.text
    assert check.json()["shared_by"]


def test_the_repository_line_and_the_note_hide_the_text_too_but_the_name_stays_as_typed() -> None:
    from tether.domain.sharing import RepoInfo
    from tether.domain.uir import UIRSession, UIRSource
    from tether.services.sharing import build_package, count_texts

    now = datetime(2026, 12, 26, tzinfo=UTC)
    session = UIRSession(id="k", source=UIRSource(agent="claude", native_id="n"), created_at=now, updated_at=now)
    remote = "github.com/acme/api"
    repo = RepoInfo(remote_url=f"https://{remote}", remote_key=remote, branch="for-acme", commit="a" * 40)

    assert count_texts(session, ["acme"], repo)[0].records == 3
    manifest = build_package(session, shared_by="Dana of acme", note="ask acme", hide=["acme"], repo=repo).manifest

    assert manifest.repo is not None
    assert manifest.repo.remote_key == "github.com/[hidden by sharer]/api"
    assert "acme" not in manifest.model_dump_json(exclude={"shared_by"})
    assert manifest.shared_by == "Dana of acme"


def test_a_package_that_still_has_the_text_is_not_made(monkeypatch: pytest.MonkeyPatch) -> None:
    from tether.domain.uir import UIRSession, UIRSource
    from tether.services import sharing
    from tether.services.packages import PackageError

    now = datetime(2026, 12, 26, tzinfo=UTC)
    session = UIRSession(
        id="k", source=UIRSource(agent="claude", native_id="n"), title="hunter22", created_at=now, updated_at=now
    )
    monkeypatch.setattr(sharing.TextHider, "hide", lambda self, value, kept: value)
    with pytest.raises(PackageError, match="could not be hidden everywhere") as refused:
        _packed(session, ["hunter22"])
    assert "hunter22" not in str(refused.value)
