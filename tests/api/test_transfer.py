"""Send a session from Claude Code to Codex and back (FR-SES-11, AC-8 on the fixtures)."""

import hashlib
import io
import json
import os
import re
import sqlite3
import time
import zipfile
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.codex.rollouts import Rollout
from tests.adapters.codex.test_thread_row import COLUMNS as THREADS_COLUMNS
from tests.api.conftest import Api, local_folder, signed_in_api
from tests.engine.test_snapshot import tree
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.codex.adapter import Adapter as CodexAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.uir import TextBlock, ThinkingBlock, ToolCallBlock, ToolResultBlock
from tether.domain.uir_rules import active_path
from tether.infra.settings import HomeMap

pytestmark = pytest.mark.usefixtures("gate_open")

CLAUDE_SESSIONS = (
    "dd7f4159-a88b-4efd-aa97-b13ae13160f9",
    "d7afa19a-b296-4261-aa15-53e5ff43b65e",
    "2cd4a07e-aabd-4749-a76c-ff895fd69b29",
)
CODEX_SESSION = "df788154-dfb4-4390-ada7-a1908d86f60e"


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


def wait(api: Api, response: Any) -> dict[str, Any]:
    assert response.status_code == 202, response.text
    job = api.services.jobs.wait(response.json()["job_id"], timeout=60)
    assert job is not None
    return api.client.get(f"/api/jobs/{job.id}").json()  # type: ignore[no-any-return]


def key_of(api: Api, native_id: str) -> str:
    with api.services.index() as conn:
        return str(conn.execute("SELECT key FROM sessions WHERE native_id = ?", (native_id,)).fetchone()[0])


def profile_of(api: Api, agent: str) -> str:
    with api.services.index() as conn:
        row = conn.execute("SELECT id FROM profiles WHERE agent = ? AND kind = 'config-dir'", (agent,)).fetchone()
    return str(row[0])


def spoken(api: Api, key: str) -> list[tuple[str, str]]:
    """What was said on the active path, as (role, text): the part of a session that has to survive a transfer."""
    with api.services.index() as conn:
        from tether.index.repo import Repo

        meta = Repo(conn).get_session(key)
    assert meta is not None
    session = api.services.reader.read(meta)
    said: list[tuple[str, str]] = []
    for message in active_path(session):
        text = "\n".join(b.text for b in message.blocks if isinstance(b, TextBlock) and b.text.strip())
        if text and message.role in ("user", "assistant"):
            said.append((message.role, text))
    return said


def new_sessions(api: Api, before: set[str]) -> list[str]:
    api.client.get("/api/sessions")
    with api.services.index() as conn:
        return [str(r[0]) for r in conn.execute("SELECT key FROM sessions") if r[0] not in before]


def all_keys(api: Api) -> set[str]:
    with api.services.index() as conn:
        return {str(r[0]) for r in conn.execute("SELECT key FROM sessions")}


@pytest.mark.parametrize("native_id", CLAUDE_SESSIONS)
def test_a_claude_session_sent_to_codex_keeps_what_was_said_and_undo_removes_it(both: Api, native_id: str) -> None:
    api = both
    key = key_of(api, native_id)
    before_keys, before = all_keys(api), tree(api.home)
    said = spoken(api, key)

    plan = api.client.post("/api/plans/transfer", json={"session": key, "target": profile_of(api, "codex")})

    assert plan.status_code == 200, plan.text
    assert tree(api.home) == before
    assert any("stays as it is" in w for w in plan.json()["warnings"])
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before_keys)
    assert new != key
    got = spoken(api, new)
    assert [t for _, t in said if t in {x for _, x in got}], "some text came across unchanged"
    assert {r for r, _ in got} <= {"user", "assistant"}
    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_thinking_is_reported_as_left_out_and_tool_calls_as_hidden_assistant_context(both: Api) -> None:
    api = both
    key = key_of(api, CLAUDE_SESSIONS[0])
    with api.services.index() as conn:
        from tether.index.repo import Repo

        meta = Repo(conn).get_session(key)
    assert meta is not None
    blocks = [b for m in active_path(api.services.reader.read(meta)) for b in m.blocks]
    thinking = sum(isinstance(b, ThinkingBlock) for b in blocks)
    calls = sum(isinstance(b, ToolCallBlock) for b in blocks)

    plan = api.client.post("/api/plans/transfer", json={"session": key, "target": profile_of(api, "codex")}).json()

    warnings = " ".join(plan["warnings"])
    assert (f"{thinking} thinking blocks left out" in warnings) == (thinking > 0)
    assert (f"{calls} tool calls carried as hidden assistant context" in warnings) == (calls > 0)


def test_a_codex_session_sent_to_claude_code_is_a_transcript_claude_code_reads_back(both: Api) -> None:
    api = both
    key = key_of(api, CODEX_SESSION)
    before_keys = all_keys(api)
    said = spoken(api, key)

    plan = api.client.post("/api/plans/transfer", json={"session": key, "target": profile_of(api, "claude")})

    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before_keys)
    assert [t for _, t in spoken(api, new)] == [t for _, t in said]
    assert [r for r, _ in spoken(api, new)] == [r for r, _ in said]


def desktop_accounts(api: Api) -> list[str]:
    with api.services.index() as conn:
        return [
            str(r[0])
            for r in conn.execute(
                "SELECT id FROM profiles WHERE agent = 'claude' AND kind = 'desktop-account' ORDER BY id"
            )
        ]


def test_a_codex_session_can_be_sent_to_a_claude_desktop_account_and_undo_removes_both_files(both: Api) -> None:
    api = both
    key = key_of(api, CODEX_SESSION)
    before_keys, before = all_keys(api), tree(api.home)
    said = spoken(api, key)
    account = desktop_accounts(api)[0]

    plan = api.client.post("/api/plans/transfer", json={"session": key, "target": account})

    assert plan.status_code == 200, plan.text
    assert tree(api.home) == before
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before_keys)
    with api.services.index() as conn:
        row = conn.execute("SELECT profile_id, native_id, title FROM sessions WHERE key = ?", (new,)).fetchone()
    assert row[0] == "claude:~/.claude", "its transcript is in the Claude Code store"
    detail = api.client.get(f"/api/sessions/{new}").json()
    assert detail["listed_in"] == [account], "and only the account it was sent to lists it"
    assert [t for _, t in spoken(api, new)] == [t for _, t in said]
    created = sorted(p for p in set(tree(api.home)) - set(before) if p.endswith((".json", ".jsonl")))
    assert sorted(p.rsplit(".", 1)[-1] for p in created) == ["json", "jsonl"], "one transcript and one pointer"
    pointer = next(api.home / p for p in created if p.endswith(".json"))
    data = json.loads(pointer.read_text(encoding="utf-8"))
    assert data["cliSessionId"] == row[1]
    assert data["sessionId"] == pointer.stem
    assert pointer.stem.startswith("local_")
    assert data["title"] == row[2]
    assert data["isArchived"] is False
    assert data["priorCliSessionIds"] == []
    assert not {"remoteMcpServersConfig", "connectorKeyHolders", "publishedArtifacts", "prs"} & set(data)
    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert tree(api.home) == before


def test_each_desktop_account_takes_its_own_pointer(both: Api) -> None:
    api = both
    key = key_of(api, CODEX_SESSION)
    accounts = desktop_accounts(api)
    assert len(accounts) >= 2
    folders = set()
    for account in accounts[:2]:
        before = set(tree(api.home))
        plan = api.client.post("/api/plans/transfer", json={"session": key, "target": account})
        assert plan.status_code == 200, plan.text
        assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
        (pointer,) = [p for p in set(tree(api.home)) - before if p.endswith(".json")]
        folders.add(str((api.home / pointer).parent))
    assert len(folders) == 2


def test_a_claude_session_cannot_be_sent_to_a_claude_desktop_account(both: Api) -> None:
    refused = both.client.post(
        "/api/plans/transfer",
        json={"session": key_of(both, CLAUDE_SESSIONS[0]), "target": desktop_accounts(both)[0]},
    )

    assert (refused.status_code, refused.json()["code"]) == (422, "UNSUPPORTED")


def test_a_session_cannot_be_sent_to_its_own_agent(both: Api) -> None:
    refused = both.client.post(
        "/api/plans/transfer", json={"session": key_of(both, CODEX_SESSION), "target": profile_of(both, "codex")}
    )

    assert (refused.status_code, refused.json()["code"]) == (422, "UNSUPPORTED")
    assert "fork" in refused.json()["detail"]


def test_a_shared_codex_session_can_be_added_to_claude_code(both: Api) -> None:
    from datetime import UTC, datetime

    from tether.index.repo import Repo
    from tether.services.sharing import build_package

    api = both
    with api.services.index() as conn:
        meta = Repo(conn).get_session(key_of(api, CODEX_SESSION))
    assert meta is not None
    session = api.services.reader.read(meta)
    package = api.client.post(
        "/api/packages",
        content=build_package(session, shared_by="Dana", now=datetime(2026, 12, 18, tzinfo=UTC)).content,
    ).json()["manifest"]["package_id"]

    plan = api.client.post(
        "/api/plans/import", json={"package": package, "target": profile_of(api, "claude"), "cwd": local_folder(api)}
    )

    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    shared = api.client.get("/api/sessions", params={"shared": True}).json()["items"]
    assert [(i["agent"], i["shared_by"]) for i in shared] == [("claude", "Dana")]


PLANTED = "sk-ant-api03-PLANTEDKEY0123456789abcdefABCDEF"  # gitleaks:allow


def scan(api: Api) -> None:
    scanner = api.services.new_scanner()
    try:
        scanner.scan_all()
    finally:
        scanner.conn.close()


def a_codex_session_with_commands(api: Api) -> str:
    """A session where Codex ran three commands, with the ids it really gives them: `ctc_` and 50 hex characters for a
    call, `ctco_` and a UUID for its output, `exec-` and a UUID for the command. The last output holds a secret."""
    native = "01a2f0c4-7b1e-7d32-9c55-000000000001"
    rollout = Rollout(api.home / ".codex", native)
    asked = [{"type": "input_text", "text": "Add a goodbye function"}]
    rollout.item("message", id="msg_01a2f0c4-7b1e-7d32-9c55-1e2f3a4b5c6d", role="user", content=asked)
    for n, printed in enumerate(("hello.py", "def hello(): ...", f"KEY is {PLANTED}")):
        script = f'const r = await tools.exec_command({{cmd: "step {n}", workdir: "/work/app"}}); text(r.output);'
        output = [{"type": "input_text", "text": printed}]
        call_id = f"call_{n}aB3dE5fG7hJ9kL1mN3pQ5r"
        ident = f"ctc_{n}" + "9f3c17ab60d4e285" * 3 + "0"
        rollout.item("custom_tool_call", id=ident, call_id=call_id, name="exec", input=script)
        command = {"type": "CommandExecution", "id": f"exec-5b0e7c1a-94d2-4f6b-8a37-c2d1e0f9b8a{n}"}
        rollout.event("item_completed", item=command)
        ident = f"ctco_01a2f0c4-7b1e-7d32-9c55-2e2f3a4b5c6{n}"
        rollout.item("custom_tool_call_output", id=ident, call_id=call_id, output=output)
    rollout.reply("Done: goodbye() is there.", id="msg_01a2f0c4-7b1e-7d32-9c55-3e2f3a4b5c6d")
    scan(api)
    return key_of(api, native)


def test_a_codex_session_with_tool_calls_keeps_every_message_when_it_is_shared(both: Api) -> None:
    """Codex's ids looked like secrets, so hiding the secrets gave many messages one id: the package still held the
    whole session, and adding it to an agent kept its last two messages and lost the prompt."""
    api = both
    key = a_codex_session_with_commands(api)

    def told(session_key: str) -> list[tuple[str, list[str]]]:
        """Each message: its role, and what it says, calls (by id) and got back."""
        from tether.index.repo import Repo

        with api.services.index() as conn:
            meta = Repo(conn).get_session(session_key)
        assert meta is not None
        return [
            (m.role, [_told(b) for b in m.blocks if not isinstance(b, ThinkingBlock)])
            for m in active_path(api.services.reader.read(meta))
        ]

    package = api.client.post(f"/api/sessions/{key}/share", json={"shared_by": "Dana", "hide_texts": [PLANTED]})
    assert package.status_code == 200, package.text
    with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
        assert PLANTED.encode() not in b"".join(archive.read(n) for n in archive.namelist())
    opened = api.client.post("/api/packages", content=package.content).json()["manifest"]
    before = all_keys(api)
    target = {"package": opened["package_id"], "target": profile_of(api, "claude"), "cwd": local_folder(api)}

    plan = api.client.post("/api/plans/import", json=target)

    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before)
    original = told(key)
    assert [role for role, _ in original] == ["user", *["assistant", "tool"] * 3, "assistant"]
    assert original[0] == ("user", ["Add a goodbye function"])
    want = [(role, [text.replace(PLANTED, "[hidden by sharer]") for text in texts]) for role, texts in original]
    assert told(new) == want
    assert opened["redactions"] == 1, "the planted key and nothing else"


def as_an_older_version_made_it(package: bytes) -> bytes:
    """The package with the ids of its tool calls and their outputs hidden, as versions up to 0.2 wrote it."""
    ids = r"\b(ctc|ctco|exec)[_-][0-9a-f-]{36,}"
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package)) as source, zipfile.ZipFile(out, "w") as target:
        body = re.sub(ids, "[hidden by sharer]", source.read("session.uir.json").decode()).encode()
        manifest = json.loads(source.read("manifest.json"))
        manifest["files"]["session.uir.json"] = hashlib.sha256(body).hexdigest()
        target.writestr("manifest.json", json.dumps(manifest))
        target.writestr("session.uir.json", body)
    return out.getvalue()


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_a_package_an_older_version_damaged_opens_and_is_not_added_to_an_agent(both: Api, agent: str) -> None:
    """Such packages are in people's inboxes. Adding one gave a session of its last two messages."""
    api = both
    key = a_codex_session_with_commands(api)
    package = api.client.post(f"/api/sessions/{key}/share", json={"shared_by": "Dana"}).content
    opened = api.client.post("/api/packages", content=as_an_older_version_made_it(package))
    assert opened.status_code == 201, opened.text
    package_id = opened.json()["manifest"]["package_id"]
    before = tree(api.home)

    refused = api.client.post(
        "/api/plans/import", json={"package": package_id, "target": profile_of(api, agent), "cwd": "/work/here"}
    )

    assert (refused.status_code, refused.json()["code"]) == (422, "PACKAGE_INVALID")
    assert "This package is damaged" in refused.json()["detail"]
    assert "share the session again" in refused.json()["detail"]
    assert tree(api.home) == before
    assert api.client.get(f"/api/packages/{package_id}/messages").status_code == 200, "it can still be read"


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_a_session_that_was_interrupted_in_a_tool_call_is_shared_and_added(both: Api, agent: str) -> None:
    api = both
    native = "01a2f0c4-7b1e-7d32-9c55-000000000002"
    rollout = Rollout(api.home / ".codex", native).user("Run the tests")
    rollout.item("custom_tool_call", id="ctc_" + "9f3c17ab60d4e285" * 3 + "0b", call_id="c1", name="exec", input="x")
    scan(api)
    package = api.client.post(f"/api/sessions/{key_of(api, native)}/share", json={"shared_by": "Dana"})
    assert package.status_code == 200, package.text
    package_id = api.client.post("/api/packages", content=package.content).json()["manifest"]["package_id"]

    plan = api.client.post(
        "/api/plans/import", json={"package": package_id, "target": profile_of(api, agent), "cwd": local_folder(api)}
    )

    assert plan.status_code == 200, plan.text
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"


def _told(block: object) -> str:
    if isinstance(block, TextBlock):
        return block.text
    if isinstance(block, ToolCallBlock):
        return f"calls {block.call_id}"
    assert isinstance(block, ToolResultBlock)
    texts = [block.output] if isinstance(block.output, str) else [getattr(b, "text", "") for b in block.output]
    return f"{block.call_id} gave {' '.join(texts)}"


def test_a_codex_shell_call_becomes_a_bash_call_and_other_calls_become_assistant_text_never_a_user_message() -> None:
    from datetime import UTC, datetime

    from tether.adapters.claude.importer import TARGET as CLAUDE
    from tether.adapters.codex.importer import TARGET as CODEX
    from tether.domain.transfer import Call, Result, Text, turns_of
    from tether.domain.uir import UIRMessage, UIRSession, UIRSource

    now = datetime(2026, 12, 19, tzinfo=UTC)
    script = 'const r = await tools.exec_command({cmd:"python3 hello.py",workdir:"/w"});\ntext(r.output);\n'
    session = UIRSession(
        id="k",
        source=UIRSource(agent="codex", native_id="n"),
        created_at=now,
        updated_at=now,
        messages=[
            UIRMessage(id="1", role="user", blocks=[TextBlock(text="run it")]),
            UIRMessage(
                id="2",
                parent_id="1",
                role="assistant",
                blocks=[
                    ToolCallBlock(call_id="c1", name="exec", input={"input": script}),
                    ToolCallBlock(call_id="c2", name="update_plan", input={"plan": ["a"]}),
                ],
            ),
            UIRMessage(
                id="3",
                parent_id="2",
                role="tool",
                blocks=[ToolResultBlock(call_id="c1", output="bye\n"), ToolResultBlock(call_id="c2", output="ok")],
            ),
        ],
    )

    turns, report = turns_of(session, target=CLAUDE)

    parts = [p for t in turns for p in t.parts]
    assert Call("c1", "Bash", {"command": "python3 hello.py", "description": "Run a shell command"}) in parts
    assert Result("c1", "bye\n") in parts
    assert any(isinstance(p, Text) and "update_plan" in p.text for p in parts)
    # the call and its output that Claude Code cannot run again are assistant text; its result record is a user's
    # tool_result and nothing else is said by the user
    assert [(t.role, [type(p).__name__ for p in t.parts]) for t in turns] == [
        ("user", ["Text"]),
        ("assistant", ["Call", "Text"]),
        ("user", ["Result"]),
        ("assistant", ["Text"]),
    ]
    assert any(isinstance(p, Text) and p.hidden and p.text == "Output:\nok" for p in parts)
    assert not any(isinstance(p, Text) and "It printed" in p.text for p in parts)
    assert report.lines()[-1].endswith("(it has no way to hide them).")
    assert (report.calls_kept, report.calls_as_context) == (1, 1)
    to_codex, codex_report = turns_of(session, target=CODEX)
    assert not [p for t in to_codex for p in t.parts if isinstance(p, (Call, Result))]
    assert [t.role for t in to_codex] == ["user", "assistant"]  # the outputs are not another message from the user
    assert all(p.hidden for p in to_codex[1].parts if isinstance(p, Text))
    assert "2 tool calls carried as hidden assistant context" in " ".join(codex_report.lines())


def test_a_running_codex_warns_about_a_send_and_a_delete_and_blocks_neither(
    both: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A running Codex may write over what Tether.ai wrote, so the preview says so ("restart Codex to see it") and the
    user decides; both changes are snapshotted and can be undone."""
    api = both
    monkeypatch.setattr("tether.adapters.codex.adapter.processes_named", lambda name: [4242])
    before = all_keys(api)

    plan = api.client.post(
        "/api/plans/transfer",
        json={
            "session": key_of(api, CLAUDE_SESSIONS[0]),
            "target": profile_of(api, "codex"),
            "cwd": folder(api, "here"),
        },
    )
    assert plan.status_code == 200, plan.text
    assert any("Restart it" in c for c in plan.json()["cautions"])
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    assert new_sessions(api, before)

    delete = api.client.post("/api/plans/delete", json={"session": key_of(api, CODEX_SESSION)})
    assert delete.status_code == 200, delete.text
    assert any("Restart it" in c for c in delete.json()["cautions"])
    assert wait(api, api.client.post(f"/api/plans/{delete.json()['id']}/apply"))["status"] == "done"


def test_a_session_from_a_worktree_goes_to_the_project_with_a_note_at_the_end(both: Api) -> None:
    """The project folder, paths pointing into it, and one closing message from the assistant that Codex shows."""
    api = both
    worktree = "/work/api/.claude/worktrees/fix-login"
    with api.services.index() as conn:
        conn.execute("UPDATE sessions SET cwd = ? WHERE native_id = ?", (worktree, CLAUDE_SESSIONS[0]))
    before = all_keys(api)

    plan = api.client.post(
        "/api/plans/transfer", json={"session": key_of(api, CLAUDE_SESSIONS[0]), "target": profile_of(api, "codex")}
    )
    assert plan.status_code == 200, plan.text
    assert any("working folder changed" in w for w in plan.json()["warnings"])
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"

    (new,) = new_sessions(api, before)
    with api.services.index() as conn:
        cwd = str(conn.execute("SELECT cwd FROM sessions WHERE key = ?", (new,)).fetchone()[0])
    assert cwd == "/work/api"
    texts = [
        json.loads(line)["payload"]["message"]
        for p in (api.home / ".codex" / "sessions").rglob("*.jsonl")
        for line in p.read_text().splitlines()
        if '"agent_message"' in line and "was transferred from" in line
    ]
    assert len(texts) == 1
    assert texts[0].endswith(" to /work/api.")
    assert "The working folder changed from " in texts[0]

    explicit = api.client.post(
        "/api/plans/transfer",
        json={
            "session": key_of(api, CLAUDE_SESSIONS[0]),
            "target": profile_of(api, "codex"),
            "cwd": folder(api, "elsewhere"),
        },
    )
    assert any("/elsewhere" in w for w in explicit.json()["warnings"])


def folder(api: Api, name: str) -> str:
    """A project folder that exists: one that is typed has to."""
    made = api.home / name
    made.mkdir(exist_ok=True)
    return api.services.settings.shown(made)


def _send(api: Api, native_id: str, **params: str) -> Any:
    return api.client.post(
        "/api/plans/transfer",
        json={"session": key_of(api, native_id), "target": profile_of(api, "codex"), **params},
    )


def _rollouts(api: Api) -> list[Path]:
    return sorted(p for p in (api.home / ".codex" / "sessions").rglob("rollout-*.jsonl") if "dd7f4159" not in p.name)


def test_sending_the_same_session_again_updates_the_session_it_made_and_undo_brings_the_old_one_back(
    both: Api,
) -> None:
    api = both
    before = all_keys(api)

    first = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "first"))
    assert first.json()["title"].startswith("Send ")
    assert wait(api, api.client.post(f"/api/plans/{first.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before)
    rollout = max(_rollouts(api), key=lambda p: p.stat().st_mtime)
    text_before = rollout.read_bytes()
    notes_before = text_before.count(b"was transferred from")
    assert notes_before >= 2  # the message, its event and the end of its turn

    again = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "second"))
    assert again.status_code == 200, again.text
    assert again.json()["title"].startswith("Update the Codex session made from")
    assert any("updated, not a second one" in w for w in again.json()["warnings"])
    assert not any("continued" in c for c in again.json()["cautions"])
    assert wait(api, api.client.post(f"/api/plans/{again.json()['id']}/apply"))["status"] == "done"
    assert new_sessions(api, before) == [new], "no second session was made"

    text_after = rollout.read_bytes()
    assert text_after.count(b"was transferred from") == notes_before, "the old note is replaced, notes do not pile up"
    assert b"/second" in text_after
    assert b"changed from" in text_after
    assert text_after != text_before

    operations = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operations[0]['id']}/undo", json={}))["status"] == "done"
    assert rollout.read_bytes() == text_before
    third = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "second"))
    assert third.json()["title"].startswith("Update the Codex"), "undoing the update leaves the first transfer known"


def test_a_session_continued_in_codex_is_a_caution_and_one_written_a_moment_ago_is_refused(both: Api) -> None:
    api = both
    before = all_keys(api)
    first = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "first"))
    assert wait(api, api.client.post(f"/api/plans/{first.json()['id']}/apply"))["status"] == "done"
    assert new_sessions(api, before)
    rollout = max(_rollouts(api), key=lambda p: p.stat().st_mtime)

    with rollout.open("ab") as handle:
        handle.write(b'{"type":"event_msg","payload":{"type":"agent_message","message":"continued in Codex"}}\n')
    later = time.time() + 3  # after Tether.ai finished its own write: this one is Codex's
    os.utime(rollout, (later, later))
    again = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "second"))
    assert any("continued after it was sent" in c for c in again.json()["cautions"])
    # written just now by Codex, not by Tether.ai: wait for it to be quiet
    assert api.client.post(f"/api/plans/{again.json()['id']}/apply").status_code == 409

    quiet = time.time() - 120
    os.utime(rollout, (quiet, quiet))
    again = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "second"))
    assert wait(api, api.client.post(f"/api/plans/{again.json()['id']}/apply"))["status"] == "done"
    assert b"continued in Codex" not in rollout.read_bytes()


def test_a_session_whose_copy_is_gone_is_sent_as_a_new_one(both: Api) -> None:
    api = both
    before = all_keys(api)
    first = _send(api, CLAUDE_SESSIONS[0])
    assert wait(api, api.client.post(f"/api/plans/{first.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before)
    delete = api.client.post("/api/plans/delete", json={"session": new})
    assert wait(api, api.client.post(f"/api/plans/{delete.json()['id']}/apply"))["status"] == "done"
    api.client.get("/api/sessions")

    again = _send(api, CLAUDE_SESSIONS[0])
    assert again.json()["title"].startswith("Send "), again.json()["title"]


def test_a_session_sent_to_codex_gets_the_row_the_clients_list_it_from_and_update_and_undo_keep_it_right(
    both: Api,
) -> None:
    """The terminal and the desktop app list from `threads` in `state_5.sqlite`, not from the rollout folder."""
    api = both
    database = api.home / ".codex" / "state_5.sqlite"
    with closing(sqlite3.connect(database)) as conn:  # the database a Codex that has run before has
        conn.execute(f"CREATE TABLE threads ({THREADS_COLUMNS})")
        conn.commit()

    def rows() -> list[tuple[str, str]]:
        with closing(sqlite3.connect(database)) as conn:
            return [(str(r[0]), str(r[1])) for r in conn.execute("SELECT id, cwd FROM threads")]

    known = {r[0] for r in rows()}
    first = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "first"))
    assert wait(api, api.client.post(f"/api/plans/{first.json()['id']}/apply"))["status"] == "done"
    (made,) = [r for r in rows() if r[0] not in known]
    assert made[1] == folder(api, "first")

    again = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "second"))
    assert wait(api, api.client.post(f"/api/plans/{again.json()['id']}/apply"))["status"] == "done"
    assert [r for r in rows() if r[0] not in known] == [(made[0], folder(api, "second"))], (
        "one row, moved to the new folder"
    )

    operations = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operations[0]['id']}/undo", json={}))["status"] == "done"
    assert [r for r in rows() if r[0] not in known] == [(made[0], folder(api, "first"))]
    assert wait(api, api.client.post(f"/api/operations/{operations[1]['id']}/undo", json={}))["status"] == "done"
    assert {r[0] for r in rows()} == known, "undoing the first send takes its row away"


def test_a_session_nobody_typed_in_is_listed_in_codex_by_its_title_also_after_an_update(both: Api) -> None:
    """Codex leaves a session with an empty `preview` out of its list."""
    api = both
    database = api.home / ".codex" / "state_5.sqlite"
    with closing(sqlite3.connect(database)) as conn:
        conn.execute(f"CREATE TABLE threads ({THREADS_COLUMNS})")
        conn.commit()
    native = "5b0e7c1a-94d2-4f6b-8a37-c2d1e0f9b8a7"
    said = {"id": "msg_1", "role": "assistant", "model": "m", "content": [{"type": "text", "text": "All is well."}]}
    record = {"type": "assistant", "uuid": "a1", "parentUuid": None, "sessionId": native, "cwd": "/work/app"}
    transcript = api.home / ".claude" / "projects" / "-work-app" / f"{native}.jsonl"
    transcript.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        {**record, "timestamp": "2026-12-01T10:00:00Z", "message": said},
        {"type": "custom-title", "customTitle": "Nightly check", "sessionId": native},
    ]
    transcript.write_text("".join(json.dumps(line) + "\n" for line in lines))
    scan(api)

    def row() -> tuple[str, str]:
        with closing(sqlite3.connect(database)) as conn:
            ((preview, first),) = conn.execute("SELECT preview, first_user_message FROM threads").fetchall()
        return str(preview), str(first)

    for _ in range(2):  # sent, then sent again: the second time the row is updated
        plan = _send(api, native)
        assert plan.status_code == 200, plan.text
        assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
        assert row() == ("Nightly check (from Claude)", "")
    assert plan.json()["title"].startswith("Update the Codex session")


def test_in_a_container_the_row_names_the_rollout_by_the_host_path(both: Api) -> None:
    """Codex lists a session by the rollout path in its row; `/host-home/...` is a path only the container has."""
    api = both
    database = api.home / ".codex" / "state_5.sqlite"
    with closing(sqlite3.connect(database)) as conn:
        conn.execute(f"CREATE TABLE threads ({THREADS_COLUMNS})")
        conn.commit()
    api.services.settings.home_map = HomeMap(Path("/home/me"), api.home)

    plan = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "first"))
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"

    with closing(sqlite3.connect(database)) as conn:
        (stored,) = conn.execute("SELECT rollout_path FROM threads").fetchone()
    assert stored.startswith("/home/me/.codex/sessions/")
    assert (api.home / stored.removeprefix("/home/me/")).is_file(), "the same file, seen from the container"


def _newest_first(api: Api) -> dict[str, Any]:
    """The session the list shows first, newest update first, as the web app and the CLI ask for it."""
    first = api.client.get("/api/sessions", params={"sort": "updated", "order": "desc"}).json()["items"][0]
    assert isinstance(first, dict)
    return first


@pytest.mark.parametrize(
    ("source", "target"), [(CLAUDE_SESSIONS[0], "codex"), (CODEX_SESSION, "claude")], ids=["to-codex", "to-claude"]
)
def test_a_session_sent_to_the_other_agent_is_listed_first_updated_when_it_was_sent(
    both: Api, source: str, target: str
) -> None:
    """It is new in the target, as if made now, whenever the original was last used. Its messages keep their times."""
    api = both
    before = all_keys(api)
    assert _newest_first(api)["key"] in before
    plan = api.client.post(
        "/api/plans/transfer", json={"session": key_of(api, source), "target": profile_of(api, target)}
    )
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before)

    first = _newest_first(api)

    assert first["key"] == new
    assert abs(datetime.fromisoformat(first["updated_at"]) - datetime.now(UTC)) < timedelta(seconds=30)


def test_sending_a_session_again_lists_it_first_and_moves_the_codex_row_up(both: Api) -> None:
    """Codex lists from `threads` by recency, not by the rollout: its row has to move with the update."""
    api = both
    database = api.home / ".codex" / "state_5.sqlite"
    with closing(sqlite3.connect(database)) as conn:
        conn.execute(f"CREATE TABLE threads ({THREADS_COLUMNS})")
        conn.commit()

    def times(native: str) -> tuple[int, int, int]:
        with closing(sqlite3.connect(database)) as conn:
            row = conn.execute(
                "SELECT updated_at_ms, recency_at_ms, created_at_ms FROM threads WHERE id = ?", (native,)
            ).fetchone()
        return (int(row[0]), int(row[1]), int(row[2]))

    before = all_keys(api)
    first = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "first"))
    assert wait(api, api.client.post(f"/api/plans/{first.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before)
    with api.services.index() as conn:
        native = str(conn.execute("SELECT native_id FROM sessions WHERE key = ?", (new,)).fetchone()[0])
    updated, recency, created = times(native)
    assert updated == recency == created

    time.sleep(0.05)
    other = _send(api, CLAUDE_SESSIONS[1], cwd=folder(api, "other"))  # another session is sent, and is the newest
    assert wait(api, api.client.post(f"/api/plans/{other.json()['id']}/apply"))["status"] == "done"
    assert _newest_first(api)["key"] != new
    time.sleep(0.05)
    again = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "third"))
    assert wait(api, api.client.post(f"/api/plans/{again.json()['id']}/apply"))["status"] == "done"

    later_updated, later_recency, later_created = times(native)
    assert later_updated == later_recency > updated
    assert later_created == created
    assert _newest_first(api)["key"] == new


def test_a_codex_fork_gets_the_row_codex_lists_it_from_with_the_hosts_path(both: Api) -> None:
    api = both
    database = api.home / ".codex" / "state_5.sqlite"
    with closing(sqlite3.connect(database)) as conn:
        conn.execute("DROP TABLE IF EXISTS threads")
        conn.execute(f"CREATE TABLE threads ({THREADS_COLUMNS})")
        conn.commit()
    api.services.settings.home_map = HomeMap(host=Path("/home/me"), container=api.home)
    key = key_of(api, CODEX_SESSION)

    plan = api.client.post("/api/plans/fork", json={"session": key, "title": "My fork"})
    assert plan.status_code == 200, plan.text
    result = wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))
    assert result["status"] == "done", result

    def rows() -> list[Any]:
        with closing(sqlite3.connect(database)) as conn:
            return conn.execute("SELECT id, name, rollout_path, archived FROM threads").fetchall()

    ((native, name, rollout, archived),) = rows()
    assert (name, archived) == ("My fork", 0)
    assert rollout.startswith("/home/me/.codex/sessions/")
    assert rollout.endswith(f"{native}.jsonl")
    undo = api.client.post(f"/api/operations/{result['result']['operation_id']}/undo", json={})
    assert wait(api, undo)["status"] == "done"
    assert rows() == []


@pytest.mark.parametrize("native", [CLAUDE_SESSIONS[0], CODEX_SESSION])
def test_a_fork_is_not_named_after_a_prompt_that_was_removed(both: Api, native: str) -> None:
    api = both
    key = key_of(api, native)
    messages = api.client.get(f"/api/sessions/{key}/messages").json()["items"]
    first = next(m for m in messages if m["role"] == "user" and any(b["type"] == "text" for b in m["blocks"]))
    prompt = " ".join(next(b["text"] for b in first["blocks"] if b["type"] == "text").split())
    with api.services.index() as conn:
        conn.execute("UPDATE sessions SET title = ? WHERE key = ?", (prompt[:40], key))

    kept = api.client.post("/api/plans/fork", json={"session": key}).json()["preview"][0]["summary"]
    pruned = api.client.post("/api/plans/fork", json={"session": key, "remove": [first["id"]]})

    assert prompt[:40] in kept
    assert pruned.status_code == 200, pruned.text
    assert prompt[:40] not in pruned.json()["preview"][0]["summary"]


def test_a_typed_folder_has_to_exist_and_the_sessions_own_may_be_gone(both: Api) -> None:
    api = both
    missing = _send(api, CLAUDE_SESSIONS[0], cwd=str(api.home / "not-there"))
    assert (missing.status_code, missing.json()["code"]) == (422, "FOLDER_NOT_FOUND")
    assert "is not a folder on this computer" in missing.json()["detail"]

    key = key_of(api, CLAUDE_SESSIONS[0])
    own = api.client.get(f"/api/sessions/{key}").json()["cwd"]
    assert not Path(own).is_dir()
    for params in ({}, {"cwd": own}):
        plan = _send(api, CLAUDE_SESSIONS[0], **params)
        assert plan.status_code == 200, plan.text
        assert any("is not a folder on this computer" in w for w in plan.json()["warnings"])
