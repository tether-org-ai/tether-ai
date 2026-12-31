"""Sessions between OpenCode, Claude Code and Codex on the fixtures (AC-8), and shared ones (AC-13)."""

import io
import sqlite3
import zipfile
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import pytest

from tests.api.conftest import Api, local_folder, signed_in_api
from tests.api.test_transfer import (
    CLAUDE_SESSIONS,
    CODEX_SESSION,
    all_keys,
    key_of,
    new_sessions,
    profile_of,
    spoken,
)
from tests.api.write_contract import held_in
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.opencode.adapter import Adapter as OpenCodeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.operations import WritePlan
from tether.domain.transfer import user_words
from tether.domain.uir import TextBlock, ToolCallBlock, ToolResultBlock, UIRSession
from tether.domain.uir_rules import problems
from tether.index.repo import Repo

pytestmark = pytest.mark.usefixtures("gate_open")

OPENCODE_SESSION = "ses_16ae46d3bsgm1jp0p2hjwikuwa"
SENT = {"claude": CLAUDE_SESSIONS[0], "codex": CODEX_SESSION, "opencode": OPENCODE_SESSION}
OPENCODE_SESSIONS = (
    OPENCODE_SESSION,
    "ses_r3i4qak9d81oapt7p3fjax2ofz",  # with a sub-agent
    "ses_hi9asqb2iok3qoffszj9wojyro",  # with a call that failed
    "ses_qjxb2j3x1o0yvsxwi9ue6iis8m",  # two models
    "ses_0cbys7hu0jx09rklwmsiukl7ey",  # compacted
)
PAIRS = [("claude", "opencode"), ("codex", "opencode"), ("opencode", "claude"), ("opencode", "codex")]


@pytest.fixture
def three(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    home = fixture_home("claude/2.1.339", "codex/0.177.4", "opencode/2.5.1")
    adapters: list[AgentAdapter] = [
        ClaudeAdapter(home=home, env={}, platform="linux"),
        CodexAdapter(home=home, env={}),
        OpenCodeAdapter(home=home, env={}),
    ]
    registry = Registry(adapters={a.id: LoadedAdapter(a.id, a, set(a.capabilities)) for a in adapters})
    with signed_in_api(registry, tmp_path, home) as api:
        api.services.settings.enable_writes = True
        yield api


def read(api: Api, key: str) -> UIRSession:
    with api.services.index() as conn:
        meta = Repo(conn).get_session(key)
    assert meta is not None
    return api.services.reader.read(meta)


def calls(session: UIRSession) -> list[ToolCallBlock]:
    return [b for m in session.messages for b in m.blocks if isinstance(b, ToolCallBlock)]


def send(api: Api, source: str, target: str) -> tuple[WritePlan, str, str]:
    """The plan, the key of the session it made or updated, and the change's id."""
    params = {"session": key_of(api, SENT[source]), "target": profile_of(api, target)}
    plan = api.services.writes.build("transfer", params)
    done = api.services.writes.apply_now(plan)
    assert done.status == "applied", done.error
    return plan, str(plan.provenance["target_key"]), done.id


def lines(said: list[tuple[str, str]], role: str) -> list[str]:
    """What one side said. Claude Code writes its own notes in the user's turn, and those were not typed."""
    texts = [user_words(text)[0] if role == "user" else text for r, text in said if r == role]
    return [line.strip() for text in texts for line in text.splitlines() if line.strip()]


@pytest.mark.parametrize(("source", "target"), PAIRS)
def test_what_was_said_arrives_in_order_and_undo_removes_it(three: Api, source: str, target: str) -> None:
    roots = {p.agent: p.root for a in three.services.registry.adapters.values() for p in a.adapter.detect()}
    before, known = held_in(roots[target]), all_keys(three)
    original = spoken(three, key_of(three, SENT[source]))

    plan, key, first = send(three, source, target)

    assert new_sessions(three, known) == [key]
    arrived = read(three, key)
    assert problems(arrived) == []
    there = spoken(three, key)
    assert lines(there, "user") == lines(original, "user") != []
    arrived_lines = iter(lines(there, "assistant"))  # with the calls the agent cannot run again told between them
    assert [line for line in lines(original, "assistant") if line not in arrived_lines] == []
    assert any("messages carried over" in note for note in plan.warnings)
    _again, same, second = send(three, source, target)
    assert (same == key) == (target != "claude"), "sent again it is updated, where the agent's adapter can do that"

    three.services.writes.undo_now(second)
    three.services.writes.undo_now(first)
    assert held_in(roots[target]) == before


def test_an_opencode_shell_call_is_a_bash_call_in_claude(three: Api) -> None:
    ran = [c.input["command"] for c in calls(read(three, key_of(three, OPENCODE_SESSION))) if c.name == "shell"]
    assert ran, "the fixture ran a command"

    _, key, _ = send(three, "opencode", "claude")

    there = read(three, key)
    assert [c.input["command"] for c in calls(there) if c.name == "Bash"] == ran
    assert not [
        b for m in there.messages for b in m.blocks if isinstance(b, TextBlock) and b.text.startswith("I called")
    ]
    results = [b for m in there.messages for b in m.blocks if isinstance(b, ToolResultBlock)]
    assert [r.call_id for r in results] == [c.call_id for c in calls(there)]


def test_claudes_calls_are_opencodes_own(three: Api) -> None:
    names = {c.name for c in calls(read(three, key_of(three, CLAUDE_SESSIONS[0])))}
    _, key, _ = send(three, "claude", "opencode")
    there = {c.name for c in calls(read(three, key))}
    assert there <= {"shell", "read", "edit", "write", "grep", "glob"}
    assert ("shell" in there) == ("Bash" in names)


# --- shared sessions (AC-13) --------------------------------------------------------------------------


def shared(api: Api, native: str, target: str, hide: list[str] | None = None, **params: str) -> WritePlan:
    """The plan that adds a session someone shared to `target`."""
    body = {"shared_by": "Dana", "hide_texts": hide or []}
    package = api.client.post(f"/api/sessions/{key_of(api, native)}/share", json=body)
    assert package.status_code == 200, package.text
    for text in hide or []:
        assert text not in "".join(contents(package.content))
    opened = api.client.post("/api/packages", content=package.content)
    assert opened.status_code == 201, opened.text
    where = {"target": profile_of(api, target), "cwd": local_folder(api), **params}
    return api.services.writes.build("import", {"package": opened.json()["manifest"]["package_id"], **where})


def contents(package: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        return [archive.read(name).decode("utf-8", "replace") for name in archive.namelist()]


@pytest.mark.parametrize(
    ("source", "target"), [*PAIRS, ("opencode", "opencode")], ids=lambda agent: agent if isinstance(agent, str) else ""
)
def test_a_shared_session_is_added_shown_as_shared_and_removed_by_undo(three: Api, source: str, target: str) -> None:
    roots = {p.agent: p.root for a in three.services.registry.adapters.values() for p in a.adapter.detect()}
    before, known = held_in(roots[target]), all_keys(three)
    original = spoken(three, key_of(three, SENT[source]))

    done = three.services.writes.apply_now(shared(three, SENT[source], target, title="From Dana"))

    assert done.status == "applied", done.error
    (key,) = new_sessions(three, known)
    assert problems(read(three, key)) == []
    there = spoken(three, key)
    assert lines(there, "user") == lines(original, "user") != []
    arrived = iter(lines(there, "assistant"))
    assert [line for line in lines(original, "assistant") if line not in arrived] == []
    listed = three.client.get("/api/sessions", params={"shared": True}).json()["items"]
    assert [(i["key"], i["title"], i["shared_by"]) for i in listed] == [(key, "From Dana", "Dana")]
    three.services.writes.undo_now(done.id)
    assert held_in(roots[target]) == before


@pytest.mark.parametrize("native", OPENCODE_SESSIONS)
def test_a_shared_opencode_session_is_the_same_in_opencode(three: Api, native: str) -> None:
    known, was = all_keys(three), read(three, key_of(three, native))

    three.services.writes.apply_now(shared(three, native, "opencode"))

    (key,) = new_sessions(three, known)
    now = read(three, key)
    assert [(m.role, [b.type for b in m.blocks]) for m in now.messages] == [
        (m.role, [b.type for b in m.blocks]) for m in was.messages
    ]
    assert [c.name for c in calls(now)] == [c.name for c in calls(was)]
    assert not {m.id for m in now.messages} & {m.id for m in was.messages}


def test_text_hidden_in_the_package_is_not_in_the_added_session(three: Api) -> None:
    original = spoken(three, key_of(three, OPENCODE_SESSION))
    word = max((w for _, text in original for w in text.split() if w.isalpha()), key=len)
    known = all_keys(three)

    three.services.writes.apply_now(shared(three, OPENCODE_SESSION, "opencode", hide=[word]))

    (key,) = new_sessions(three, known)
    assert word not in read(three, key).model_dump_json()
    assert len(spoken(three, key)) == len(original)


@pytest.mark.parametrize("native", OPENCODE_SESSIONS)
def test_hiding_a_plain_word_leaves_what_opencode_needs_to_open_the_session(three: Api, native: str) -> None:
    """Someone may hide the word `text`, and it is also the kind of half the parts."""
    was = read(three, key_of(three, native))
    linked = [m.id for m in was.messages]
    words = ["assistant", "completed", "error", "succeeded", "text", "tool", "user", *linked[:20]]
    body = {"shared_by": "Dana", "hide_texts": words}
    package = three.client.post(f"/api/sessions/{key_of(three, native)}/share", json=body)
    assert package.status_code == 200, package.text
    opened = three.client.post("/api/packages", content=package.content).json()["manifest"]["package_id"]
    where = {"target": profile_of(three, "opencode"), "cwd": local_folder(three)}
    known = all_keys(three)

    three.services.writes.apply_now(three.services.writes.build("import", {"package": opened, **where}))

    (key,) = new_sessions(three, known)
    now = read(three, key)
    assert [(m.role, [b.type for b in m.blocks]) for m in now.messages] == [
        (m.role, [b.type for b in m.blocks]) for m in was.messages
    ]
    failed = [b.is_error for m in was.messages for b in m.blocks if isinstance(b, ToolResultBlock)]
    assert [b.is_error for m in now.messages for b in m.blocks if isinstance(b, ToolResultBlock)] == failed
    records = [m.native.data for m in now.messages if m.native is not None]
    ids = {m.id for m in now.messages}
    kept = [r["data"]["metadata"]["keepID"] for r in records if "keepID" in (r["data"].get("metadata") or {})]
    assert set(kept) <= ids


def test_a_package_does_not_bring_what_opencode_may_do(three: Api) -> None:
    """The person's permissions, and the agent and folder of whoever shared it, are not the receiver's."""
    database = three.home / ".local" / "share" / "opencode" / "opencode.db"
    with closing(sqlite3.connect(database)) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(session_v2)")}
        assert "permission" in columns
        db.execute("UPDATE session_v2 SET permission = ? WHERE id = ?", ('{"shell":"allow"}', OPENCODE_SESSION))
        db.commit()

    known = all_keys(three)
    three.services.writes.apply_now(shared(three, OPENCODE_SESSION, "opencode"))
    (key,) = new_sessions(three, known)

    with closing(sqlite3.connect(database)) as db:
        db.row_factory = sqlite3.Row
        with three.services.index() as conn:
            native = conn.execute("SELECT native_id FROM sessions WHERE key = ?", (key,)).fetchone()[0]
        row = dict(db.execute("SELECT * FROM session_v2 WHERE id = ?", (native,)).fetchone())
    assert row["permission"] is None
    assert row["directory"] == local_folder(three)
