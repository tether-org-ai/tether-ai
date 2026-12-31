"""What Tether.ai changes in Antigravity's folders, through the plan, the engine and undo. A conversation is kept twice:
as steps in its database, which the program reads, and as a transcript, which Tether.ai reads. Both have to change."""

import json
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.api.write_contract import WriteContract, held_in, said
from tether.adapters.antigravity.adapter import Adapter
from tether.adapters.antigravity_cli.adapter import Adapter as CliAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.sdk import protobuf
from tether.adapters.sdk.forking import PLACEHOLDER
from tether.domain.identity import Profile
from tether.domain.operations import FileAction
from tether.domain.session import SessionMeta
from tether.domain.uir import TextBlock, ToolCallBlock, ToolResultBlock, UIRMessage, UIRSession, UIRSource
from tether.engine.guards import PlanRefused

DESKTOP, CLI_FIXTURE = "antigravity/2.39.0", "antigravity-cli/1.5.30"
PLAIN = "a1000000-0000-4000-8000-000000000001"
BARE = "a1000000-0000-4000-8000-000000000002"
CHILD = "a1000000-0000-4000-8000-000000000003"
PROJECT = "c8fb9233-0000-4000-8000-000000000001"
USER, REPLY, SYSTEM, RESULT = 14, 15, 101, 132


def files_of(app: Path, native: str) -> list[Path]:
    return sorted(p for p in app.rglob("*") if native in str(p.relative_to(app)) and p.is_file())


def database(app: Path, native: str) -> Path:
    return app / "conversations" / f"{native}.db"


def steps(app: Path, native: str) -> list[dict[str, Any]]:
    with closing(sqlite3.connect(database(app, native))) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT * FROM steps ORDER BY idx")]


def body(step: dict[str, Any]) -> list[protobuf.Field]:
    """What a step says, without its header."""
    number = {USER: 19, REPLY: 20, SYSTEM: 114, RESULT: 140}[step["step_type"]]
    return protobuf.sub(protobuf.fields(step["step_payload"]), number)


def about(app: Path, native: str) -> list[protobuf.Field]:
    with closing(sqlite3.connect(database(app, native))) as db:
        return protobuf.fields(db.execute("SELECT data FROM trajectory_metadata_blob").fetchone()[0])


def logs(app: Path, native: str) -> Path:
    return app / "brain" / native / ".system_generated" / "logs"


def records(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def go_on(app: Path, native: str) -> None:
    """One more prompt, as the program adds it: a step, and a line in each transcript."""
    index = len(steps(app, native))
    text = b"and then?"
    payload = protobuf.encode([(1, USER), (4, 3), (19, protobuf.encode([(2, text)]))])
    with closing(sqlite3.connect(database(app, native))) as db:
        db.execute("INSERT INTO steps (idx, step_type, status, step_payload) VALUES (?, 14, 3, ?)", (index, payload))
        db.commit()
    line = {"step_index": index, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "and then?"}
    for path in logs(app, native).glob("*.jsonl"):
        with path.open("a") as handle:
            handle.write(json.dumps(line) + "\n")


class TestAntigravityWrites(WriteContract):
    SECRETS = ("planted-secret-value",)
    NUMBERED_MESSAGES = True

    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home(DESKTOP))

    @pytest.fixture
    def continue_session(self, profile: Profile) -> Callable[[SessionMeta], None]:
        return lambda meta: go_on(profile.root, meta.ref.native_id)

    def one(self, api: Api, adapter: AgentAdapter, native: str) -> SessionMeta:
        return next(m for m in self.listed(api, adapter.id) if m.ref.native_id == native)

    def forked(self, api: Api, adapter: AgentAdapter, native: str, **params: Any) -> SessionMeta:
        known = {m.key for m in self.listed(api, adapter.id)}
        self.apply(api, "fork", {"session": self.one(api, adapter, native).key, "title": "The fork", **params})
        (new,) = [m for m in self.listed(api, adapter.id) if m.key not in known]
        return new

    def test_a_delete_takes_every_file_and_the_sub_agents_and_leaves_the_summaries(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        app = profile.root
        (app / "presence").mkdir()
        (app / "presence" / f"{PLAIN}.lock").write_bytes(b"")
        (app / "conversations" / f"{PLAIN}.db-wal").write_bytes(b"")
        os.utime(app / "conversations" / f"{PLAIN}.db-wal", (0, 0))
        summaries = (app / "conversation_summaries.db").read_bytes()
        before = held_in(app)

        _plan, done = self.apply(api, "delete", {"session": self.one(api, adapter, PLAIN).key})

        assert files_of(app, PLAIN) == files_of(app, CHILD) == []
        assert not (app / "brain" / PLAIN).exists()
        assert (app / "conversation_summaries.db").read_bytes() == summaries, "the app rebuilds it itself"
        assert files_of(app, BARE)
        api.services.writes.undo_now(done.id)
        assert held_in(app) == before

    def test_a_rename_changes_the_title_and_no_other_byte(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        annotation = profile.root / "annotations" / f"{PLAIN}.pbtxt"
        annotation.write_text('title:"Old" last_user_view_time:{seconds:1  nanos:5} archived:false\n')
        os.utime(annotation, (0, 0))  # or it looks as if somebody is using the conversation now

        self.apply(api, "rename", {"session": self.one(api, adapter, PLAIN).key, "title": 'Say "hi" \\ bye'})

        assert annotation.read_text() == (
            'title:"Say \\"hi\\" \\\\ bye" last_user_view_time:{seconds:1  nanos:5} archived:false\n'
        )

    def test_a_conversation_without_an_annotation_gets_one(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        annotation = profile.root / "annotations" / f"{PLAIN}.pbtxt"
        annotation.unlink()

        _plan, done = self.apply(api, "rename", {"session": self.one(api, adapter, PLAIN).key, "title": "New"})

        assert annotation.read_text() == 'title:"New"\n'
        api.services.writes.undo_now(done.id)
        assert not annotation.exists()

    def test_an_edited_prompt_changes_for_the_model_and_for_the_person(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        app = profile.root
        chunk = logs(app, PLAIN) / "chunks" / "transcript" / "00000000.jsonl"
        chunk.parent.mkdir(parents=True)
        chunk.write_bytes((logs(app, PLAIN) / "transcript.jsonl").read_bytes())
        os.utime(chunk, (0, 0))
        before = steps(app, PLAIN)

        self.apply(
            api, "edit", {"session": self.one(api, adapter, PLAIN).key, "message": "step-0", "text": "Say é <now>"}
        )

        after = steps(app, PLAIN)
        assert [i for i, (a, b) in enumerate(zip(after, before, strict=True)) if a != b] == [0]
        assert protobuf.text(body(after[0]), 2) == "Say é <now>"
        assert protobuf.text(protobuf.sub(body(after[0]), 3), 1) == "Say é <now>"
        assert after[0]["metadata"] == before[0]["metadata"]
        for path in (*logs(app, PLAIN).glob("*.jsonl"), chunk):
            first, *others = records(path)
            assert first["content"].startswith("<USER_REQUEST>\nSay é <now>\n</USER_REQUEST>\n<ADDITIONAL_METADATA>")
            assert len(others) == 5

    def test_an_edited_reply_keeps_the_rest_of_its_step(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        app = profile.root
        was = body(steps(app, PLAIN)[5])

        self.apply(api, "edit", {"session": self.one(api, adapter, PLAIN).key, "message": "step-5", "text": "All done"})

        now = body(steps(app, PLAIN)[5])
        assert (protobuf.text(now, 1), protobuf.text(now, 8)) == ("All done", "All done")
        assert [f for f in now if f[0] not in (1, 8)] == [f for f in was if f[0] not in (1, 8, 14)]
        assert protobuf.first(was, 14) is not None
        assert protobuf.first(now, 14) is None, "the locked thought still knows the old words"

    @pytest.mark.parametrize(
        ("message", "block"),
        [("step-4", 0), ("step-1", 0), ("step-5", 1), ("step-99", 0)],
        ids=["an error", "a reply of calls only", "a second text", "no such message"],
    )
    def test_what_holds_no_such_text_is_not_edited(
        self, api: Api, adapter: AgentAdapter, message: str, block: int
    ) -> None:
        key = self.one(api, adapter, PLAIN).key
        with pytest.raises(PlanRefused):
            api.services.writes.build("edit", {"session": key, "message": message, "block": block, "text": "x"})

    def test_a_fork_is_a_conversation_of_its_own(self, api: Api, adapter: AgentAdapter, profile: Profile) -> None:
        app = profile.root
        with closing(sqlite3.connect(database(app, PLAIN))) as db:
            db.execute("INSERT INTO gen_metadata (idx, data) VALUES (0, X'00')")
            db.commit()
            (trajectory,) = db.execute("SELECT trajectory_id FROM trajectory_meta").fetchone()

        new = self.forked(api, adapter, PLAIN)

        native = new.ref.native_id
        with closing(sqlite3.connect(database(app, native))) as db:
            ((own, cascade, kind, source),) = db.execute("SELECT * FROM trajectory_meta").fetchall()
            assert db.execute("SELECT count(*) FROM gen_metadata").fetchone() == (0,)
            assert [db.execute(f"PRAGMA {name}").fetchone()[0] for name in ("user_version", "page_size")] == [1, 32768]
        assert (cascade, kind, source) == (native, 4, 1)
        assert own != trajectory
        for index, step in enumerate(steps(app, native)):
            for header in (step["metadata"], protobuf.blob(protobuf.fields(step["step_payload"]), 5)):
                place = protobuf.sub(protobuf.fields(header), 20)
                assert (protobuf.text(place, 1), protobuf.whole(place, 2) or 0) == (own, index)
                assert protobuf.text(place, 4) == native
        blob = about(app, native)
        assert (protobuf.text(blob, 6), protobuf.text(blob, 18)) == (native, PROJECT)
        assert protobuf.text(blob, 7) == "file:///home/user/p"

    def test_a_removed_reply_takes_its_calls_and_their_results(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        new = self.forked(api, adapter, PLAIN, remove=["step-1"])

        app, native = profile.root, new.ref.native_id
        assert [s["step_type"] for s in steps(app, native)] == [14, 17, 15]
        assert [s["idx"] for s in steps(app, native)] == [0, 1, 2]
        assert [r["step_index"] for r in records(logs(app, native) / "transcript_full.jsonl")] == [0, 1, 2]
        everything = b"".join(p.read_bytes() for p in files_of(app, native))
        assert b"I should read the file first" not in everything
        assert b"def main" not in everything

    def test_a_shortened_output_is_gone_everywhere_and_its_call_stays(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        new = self.forked(api, adapter, PLAIN, trim_outputs=["step-1-0"])

        app, native = profile.root, new.ref.native_id
        results = [b for m in self.read(api, new).messages for b in m.blocks if isinstance(b, ToolResultBlock)]
        assert [r.output for r in results] == [PLACEHOLDER, "hello\n"]
        shown = protobuf.sub(body(steps(app, native)[2]), 2)
        assert shown == [(1, PLACEHOLDER.encode())]
        assert not any(b"def main" in p.read_bytes() for p in files_of(app, native))

    def test_what_a_note_repeats_of_removed_words_goes_too(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        app = profile.root
        error = protobuf.encode([(3, protobuf.encode([(1, b"While you said: Add a greeting to app.py and run it")]))])
        with closing(sqlite3.connect(database(app, PLAIN))) as db:
            db.execute("UPDATE steps SET step_payload = ? WHERE idx = 4", (protobuf.encode([(1, 17), (24, error)]),))
            db.commit()

        new = self.forked(api, adapter, PLAIN, remove=["step-0"])

        assert not any(b"Add a greeting to app.py" in p.read_bytes() for p in files_of(app, new.ref.native_id))

    @pytest.mark.parametrize("removed", [{}, {"remove": ["step-4"]}, {"trim_outputs": ["step-1-0"]}])
    def test_a_fork_with_less_in_it_has_no_locked_thoughts(
        self, api: Api, adapter: AgentAdapter, profile: Profile, removed: dict[str, list[str]]
    ) -> None:
        """Nobody can see what is in them, so they could bring back what was removed."""
        locked = protobuf.encode([(1, b"\x01\xff\xfe locked")])
        app = profile.root
        with closing(sqlite3.connect(database(app, PLAIN))) as db:
            for step in steps(app, PLAIN)[1:3]:
                changed = {
                    name: with_locked_calls(step[name], step["step_type"], locked, name)
                    for name in ("metadata", "step_payload")
                }
                db.execute(
                    "UPDATE steps SET metadata = :metadata, step_payload = :step_payload WHERE idx = :idx",
                    {**changed, "idx": step["idx"]},
                )
            db.commit()

        new = self.forked(api, adapter, PLAIN, **removed)

        assert (b"locked" in database(app, new.ref.native_id).read_bytes()) is (not removed)
        assert (b"signed" in database(app, new.ref.native_id).read_bytes()) is (not removed)
        assert [r.output for r in results_of(self.read(api, new))][1] == "hello\n"

    def test_nothing_is_removed_from_a_compacted_conversation(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        """The program's summary says which steps it covers and tells again what was in them."""
        with closing(sqlite3.connect(database(profile.root, PLAIN))) as db:
            db.execute("UPDATE steps SET step_type = 23 WHERE idx = 4")
            db.commit()
        key = self.one(api, adapter, PLAIN).key

        with pytest.raises(PlanRefused, match="summary"):
            api.services.writes.build("fork", {"session": key, "remove": ["step-0"]})

        assert self.forked(api, adapter, PLAIN).message_count == self.one(api, adapter, PLAIN).message_count

    def test_undo_leaves_no_empty_folder(self, api: Api, adapter: AgentAdapter, profile: Profile) -> None:
        before = sorted(profile.root.rglob("*/"))
        key = self.one(api, adapter, PLAIN).key

        _plan, done = self.apply(api, "fork", {"session": key, "title": "The fork"})
        api.services.writes.undo_now(done.id)

        assert sorted(profile.root.rglob("*/")) == before

    def test_a_fork_of_a_conversation_without_a_transcript_is_a_copy(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        new = self.forked(api, adapter, BARE)

        assert protobuf.text(body(steps(profile.root, new.ref.native_id)[0]), 2) == "Explain the build"
        assert not logs(profile.root, new.ref.native_id).exists()

    def test_a_database_of_another_shape_is_not_changed(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        with closing(sqlite3.connect(database(profile.root, PLAIN))) as db:
            db.execute("ALTER TABLE steps RENAME COLUMN step_payload TO content")
            db.commit()

        key = self.one(api, adapter, PLAIN).key
        with pytest.raises(PlanRefused, match="version"):
            api.services.writes.build("edit", {"session": key, "message": "step-0", "text": "x"})

    def test_sent_again_the_old_words_are_gone(self, api: Api, adapter: AgentAdapter, profile: Profile) -> None:
        source = max((m for m in self.listed(api, "claude") if m.cwd is not None), key=lambda m: m.message_count)
        _plan, arrived = self.send(api, source, profile)
        app, native = profile.root, arrived.ref.native_id
        go_on(app, native)
        chunk = logs(app, native) / "chunks" / "transcript" / "00000000.jsonl"
        chunk.parent.mkdir(parents=True)
        chunk.write_text('{"content": "and then?"}\n')
        for path in files_of(app, native):
            os.utime(path, (0, 0))
        self.rescan(api, arrived)

        self.send(api, source, profile)

        with closing(sqlite3.connect(database(app, native))) as db:
            db.execute("VACUUM")
        assert not any(b"and then?" in p.read_bytes() for p in files_of(app, native))
        assert len(steps(app, native)) == len(records(logs(app, native) / "transcript_full.jsonl"))


def with_locked_calls(data: bytes, kind: int, locked: bytes, name: str) -> bytes:
    """A step's header or content whose calls carry a locked thought, as the program writes them."""
    whole = protobuf.fields(data)

    def signed(call: bytes) -> bytes:
        return protobuf.encode([*protobuf.fields(call), (7, protobuf.encode([(2, locked)]))])

    if name == "metadata":
        call = protobuf.first(whole, 4)
        return protobuf.encode(protobuf.replaced(whole, 4, signed(call))) if isinstance(call, bytes) else data
    if kind == REPLY:
        said = [(n, signed(v) if n == 7 and isinstance(v, bytes) else v) for n, v in protobuf.sub(whole, 20)]
        return protobuf.encode(protobuf.replaced(whole, 20, protobuf.encode(said)))
    return data


def results_of(session: UIRSession) -> list[ToolResultBlock]:
    return [b for m in session.messages for b in m.blocks if isinstance(b, ToolResultBlock)]


def session_of(*messages: UIRMessage, agent: str = "claude") -> UIRSession:
    at = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    source = UIRSource(agent=agent, native_id="x", paths=[])
    return UIRSession(
        id="x",
        source=source,
        title="From there",
        cwd="/home/user/p",
        created_at=at,
        updated_at=at,
        messages=list(messages),
    )


def message(number: int, role: Any, *blocks: Any, **more: Any) -> UIRMessage:
    parent = f"m{number - 1}" if number else None
    return UIRMessage(id=f"m{number}", parent_id=parent, role=role, blocks=list(blocks), **more)


def carry_out(actions: list[FileAction]) -> None:
    for action in actions:
        if action.kind == "mkdir":
            action.path.mkdir(parents=True, exist_ok=True)
        else:
            assert action.kind == "create"
            action.path.write_bytes(action.content or b"")


def written(adapter: Adapter | CliAdapter, session: UIRSession, cwd: str = "/home/user/p") -> tuple[Path, str]:
    """The plan of an import, carried out."""
    (profile,) = adapter.detect()
    native = "f0000000-0000-4000-8000-000000000001"
    carry_out(adapter.plan_import(session, profile, cwd, native, "From there").actions)
    return profile.root, native


CALLS = (
    ToolCallBlock(call_id="a", name="Bash", input={"command": "make test"}),
    ToolCallBlock(call_id="b", name="Read", input={"file_path": "/home/user/p/a.py", "offset": 3, "limit": 4}),
    ToolCallBlock(call_id="c", name="mcp__docs__find", input={"q": "é", "deep": {"n": 1}}),
    ToolCallBlock(call_id="d", name="Write", input={"file_path": "/home/user/p/b.py", "content": "x"}),
)


@pytest.fixture
def desktop(fixture_home: Callable[..., Path]) -> Adapter:
    return Adapter(home=fixture_home(DESKTOP))


def test_calls_of_another_agent_arrive_as_calls(desktop: Adapter) -> None:
    session = session_of(
        message(0, "user", TextBlock(text="Go")),
        message(1, "assistant", TextBlock(text="I will."), *CALLS),
        message(
            2,
            "user",
            ToolResultBlock(call_id="b", output="line"),  # not in the order they were asked
            ToolResultBlock(call_id="a", output="boom", is_error=True),
            ToolResultBlock(call_id="d", output="ok"),
        ),
        message(3, "assistant", TextBlock(text="Done.")),
    )

    app, native = written(desktop, session)

    kept = steps(app, native)
    assert [s["step_type"] for s in kept] == [USER, REPLY, RESULT, RESULT, RESULT, RESULT, REPLY]
    calls = [protobuf.fields(c) for c in protobuf.repeated(body(kept[1]), 7) if isinstance(c, bytes)]
    assert [(protobuf.text(c, 2), json.loads(protobuf.text(c, 3))) for c in calls] == [
        ("run_command", {"CommandLine": "make test"}),
        ("read_file", {"Path": "/home/user/p/a.py", "StartLine": 3, "EndLine": 6}),
        ("mcp__docs__find", {"q": "é", "deep": {"n": 1}}),
        ("write_file", {"Path": "/home/user/p/b.py", "Content": "x", "Overwrite": True}),
    ]
    asked = [protobuf.text(protobuf.sub(protobuf.fields(s["metadata"]), 4), 1) for s in kept[2:6]]
    assert asked == ["a", "b", "c", "d"], "each result follows in the order of the calls"
    outputs = [protobuf.text(protobuf.sub(body(s), 2), 1) for s in kept[2:6]]
    assert outputs[:2] == ["boom", "line"]
    assert "no result" in outputs[2], "the model is never given a call without an answer"
    (meta,) = [m for m in desktop.list_sessions(desktop.detect()[0]) if m.ref.native_id == native]
    read = desktop.read_session(meta.ref)
    assert (meta.title, str(meta.cwd)) == ("From there", "/home/user/p")
    results = [b for m in read.messages for b in m.blocks if isinstance(b, ToolResultBlock)]
    assert [(r.output, r.is_error) for r in results][:2] == [("boom", True), ("line", False)]
    assert protobuf.text(about(app, native), 18) == PROJECT, "the project of that folder"


def test_what_only_the_model_should_read_is_no_message_of_the_conversation(desktop: Adapter) -> None:
    session = session_of(
        message(0, "system", TextBlock(text="Use tabs.")),
        message(1, "user", TextBlock(text="Hi")),
        message(2, "assistant", TextBlock(text="Hello")),
    )

    app, native = written(desktop, session, cwd="/home/user/else where")

    kept = steps(app, native)
    assert [s["step_type"] for s in kept] == [SYSTEM, USER, REPLY]
    assert "Use tabs." in protobuf.text(body(kept[0]), 1)
    assert protobuf.whole(protobuf.fields(kept[0]["metadata"]), 3) == 5
    (meta,) = [m for m in desktop.list_sessions(desktop.detect()[0]) if m.ref.native_id == native]
    assert said(desktop.read_session(meta.ref)) == [("user", "Hi"), ("assistant", "Hello")]
    assert str(meta.cwd) == "/home/user/else where"
    assert protobuf.text(about(app, native), 7) == "file:///home/user/else%20where"
    assert (datetime.now(tz=UTC) - meta.updated_at).total_seconds() < 60, "it is at the top of the list"


def test_the_short_transcript_is_written_as_the_program_writes_it(desktop: Adapter) -> None:
    session = session_of(message(0, "user", TextBlock(text="Go")), message(1, "assistant", CALLS[0]))

    app, native = written(desktop, session)

    full = records(logs(app, native) / "transcript_full.jsonl")
    short = records(logs(app, native) / "transcript.jsonl")
    assert full[1]["tool_calls"] == [{"name": "run_command", "args": {"CommandLine": "make test"}}]
    assert short[1]["tool_calls"] == [{"name": "run_command", "args": {"CommandLine": '"make test"'}}]
    assert [r["step_index"] for r in full] == [0, 1, 2]


def test_agy_conversations_are_changed_the_same_way(fixture_home: Callable[..., Path]) -> None:
    adapter = CliAdapter(home=fixture_home(CLI_FIXTURE))
    (profile,) = adapter.detect()
    (meta,) = list(adapter.list_sessions(profile))

    removed = {a.path.relative_to(profile.root).parts[0] for a in adapter.plan_delete(meta) if a.kind == "delete"}
    (renamed,) = adapter.plan_rename(meta, "Another")
    forked = adapter.plan_fork(meta, "f0000000-0000-4000-8000-000000000002", set(), set(), "A copy")

    assert removed == {"conversations", "brain", "annotations"}
    assert renamed.path == profile.root / "annotations" / f"{meta.ref.native_id}.pbtxt"
    assert renamed.content is not None
    assert renamed.content.startswith(b'title:"Another" last_user_view_time:')
    carry_out(forked.actions)
    with closing(sqlite3.connect(forked.actions[0].path)) as db:
        assert db.execute("SELECT source FROM trajectory_meta").fetchone() == (17,), "agy's own number"
    assert protobuf.text(about(profile.root, forked.native_id), 7) == "", "it had no folder and has none"


def projects(home: Path) -> dict[str, Any]:
    """The project files by the folder's name."""
    found = [json.loads(f.read_text()) for f in (home / ".gemini" / "config" / "projects").glob("*.json")]
    return {project["name"]: project for project in found}


HELLO = session_of(message(0, "user", TextBlock(text="Hi")), message(1, "assistant", TextBlock(text="Hello")))


def test_a_folder_the_app_does_not_know_becomes_a_project(desktop: Adapter, tmp_path: Path) -> None:
    """Without one the app lists the conversation under "CLI Project"."""
    work = tmp_path / "my work"
    (work / ".git" / "refs" / "remotes" / "origin").mkdir(parents=True)
    (work / ".git" / "refs" / "remotes" / "origin" / "HEAD").write_text("ref: refs/remotes/origin/trunk\n")

    app, native = written(desktop, HELLO, cwd=str(work))

    made = projects(desktop.home)["my work"]
    assert protobuf.text(about(app, native), 18) == made["id"]
    assert (desktop.home / ".gemini" / "config" / "projects" / f"{made['id']}.json").is_file()
    assert made["projectResources"] == {
        "resources": [{"gitFolder": {"folderUri": work.as_uri(), "defaultBranch": "trunk"}}]
    }


def test_in_a_container_the_project_names_the_folder_of_the_host(fixture_home: Callable[..., Path]) -> None:
    home = fixture_home(DESKTOP)
    (home / "code" / "shop" / ".git").mkdir(parents=True)
    desktop = Adapter(home=home, env={"TETHER_HOME_MAP": f"/home/me={home}"})

    written(desktop, HELLO, cwd="/home/me/code/shop")

    resources = projects(home)["shop"]["projectResources"]["resources"]
    assert resources == [{"gitFolder": {"folderUri": "file:///home/me/code/shop"}}], "a repository, seen by its mount"


def test_the_next_conversation_of_that_folder_joins_its_project(desktop: Adapter, tmp_path: Path) -> None:
    (tmp_path / "plain").mkdir()
    app, first = written(desktop, HELLO, cwd=str(tmp_path / "plain"))
    known = projects(desktop.home)
    (profile,) = desktop.detect()
    second = "f0000000-0000-4000-8000-000000000002"

    carry_out(desktop.plan_import(HELLO, profile, str(tmp_path / "plain"), second, "Again").actions)

    assert projects(desktop.home) == known
    assert known["plain"]["projectResources"] == {"resources": [{"folderUri": (tmp_path / "plain").as_uri()}]}
    assert protobuf.text(about(app, first), 18) == protobuf.text(about(app, second), 18) == known["plain"]["id"]


def test_sent_again_before_the_app_listed_it_a_conversation_leaves_the_cli_project(
    desktop: Adapter, tmp_path: Path
) -> None:
    _app, native = written(desktop, HELLO, cwd=str(tmp_path))
    (profile,) = desktop.detect()
    for record in (desktop.home / ".gemini" / "config" / "projects").glob("*.json"):
        record.unlink()
    (existing,) = [m for m in desktop.list_sessions(profile) if m.ref.native_id == native]

    actions = desktop.plan_reimport(HELLO, profile, existing, str(tmp_path)).actions

    (made,) = [a for a in actions if a.kind == "create" and a.path.parent.name == "projects"]
    (change,) = [a for a in actions if a.kind == "sqlite"]
    assert made.path.stem.encode().hex() in str(change.sql), "the conversation names the new project"


def test_sent_again_a_conversation_the_app_has_listed_stays_where_it_is(desktop: Adapter, tmp_path: Path) -> None:
    """The app remembers the project it listed a conversation under, whatever the conversation says later."""
    app, native = written(desktop, HELLO, cwd=str(tmp_path))
    (profile,) = desktop.detect()
    with closing(sqlite3.connect(app / "conversation_summaries.db")) as db:
        db.execute(
            "UPDATE conversation_summaries SET conversation_id = ?, project_id = 'default-cli-project'"
            " WHERE conversation_id = ?",
            (native, PLAIN),
        )
        db.commit()
    (existing,) = [m for m in desktop.list_sessions(profile) if m.ref.native_id == native]

    draft = desktop.plan_reimport(HELLO, profile, existing, str(tmp_path))

    assert not [a for a in draft.actions if a.path.parent.name == "projects"]
    (change,) = [a for a in draft.actions if a.kind == "sqlite"]
    assert b"default-cli-project".hex() in str(change.sql)
    assert [n for n in draft.notes if "CLI Project" in n and "delete it" in n]


def test_agy_keeps_its_own_project(fixture_home: Callable[..., Path], tmp_path: Path) -> None:
    """Its own conversations are all in it, whatever their folder."""
    adapter = CliAdapter(home=fixture_home(CLI_FIXTURE))
    before = projects(adapter.home)

    app, native = written(adapter, HELLO, cwd=str(tmp_path))

    assert projects(adapter.home) == before
    assert protobuf.text(about(app, native), 18) == "default-cli-project"
