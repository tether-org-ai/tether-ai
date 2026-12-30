"""What Tether.ai changes in the Cursor CLI's files: through the plan, the engine and undo, on recorded sessions."""

import hashlib
import json
import sqlite3
import time
import uuid
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.api.write_contract import WriteContract, held_in, said
from tether.adapters.base import AgentAdapter
from tether.adapters.cursor_cli.adapter import Adapter
from tether.adapters.sdk import protobuf
from tether.adapters.sdk.forking import PLACEHOLDER
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta
from tether.domain.uir import TextBlock, ToolResultBlock
from tether.engine.executor import execute
from tether.engine.guards import PlanRefused

FIXTURE = "cursor-cli/2.0.21"
SECRET = "planted-planted"
PARENT = "00000008-0000-4000-8000-000000000008"
CHILD = "44d8a9af-5d6c-4dce-a80b-f78078ddfbb2"
TOOLS = "00000002-0000-4000-8000-000000000002"


def session_dir(root: Path, native: str) -> Path:
    return root / "agent-host" / "sessions" / native


def meta_of(root: Path, native: str) -> dict[str, Any]:
    stored: dict[str, Any] = json.loads((session_dir(root, native) / "meta.json").read_text())
    return stored


def items(database: Path) -> dict[str, str]:
    with closing(sqlite3.connect(database)) as db:
        return {
            str(k): v if isinstance(v, str) else v.decode() for k, v in db.execute("SELECT key, value FROM ItemTable")
        }


def prompts_missing(folder: Path) -> int:
    """How many turns of a session have no prompt."""
    with closing(sqlite3.connect(folder / "session.sqlite")) as db:
        blobs = {str(k).removeprefix("agentKv:blob:"): v for k, v in db.execute("SELECT key, value FROM cursorDiskKV")}
    root = blobs[json.loads((folder / "meta.json").read_text())["latestRootBlobIdHex"]]
    named = [t for t in protobuf.repeated(protobuf.fields(root), 8) if isinstance(t, bytes)]
    turns = [protobuf.sub(protobuf.fields(blobs[t.hex()]), 1) for t in named]
    return sum(not protobuf.repeated(turn, 1) for turn in turns)


def everything(folder: Path) -> str:
    """All that a session folder holds, its database as text."""
    found = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.name.endswith(("-wal", "-shm")):
            continue
        if path.name.endswith(".sqlite"):
            with closing(sqlite3.connect(path)) as db:
                rows = db.execute("SELECT value FROM cursorDiskKV UNION ALL SELECT value FROM ItemTable")
                found += [v if isinstance(v, str) else v.decode("utf-8", errors="replace") for (v,) in rows]
        else:
            found.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(found)


class TestWrites(WriteContract):
    SECRETS = (SECRET,)

    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home(FIXTURE), env={})

    @pytest.fixture
    def continue_session(self, profile: Profile) -> Callable[[SessionMeta], None]:
        def go_on(meta: SessionMeta) -> None:
            """One more turn, as the CLI adds it: new blobs, a new root, and meta.json naming it."""
            folder = session_dir(profile.root, meta.ref.native_id)
            stored = meta_of(profile.root, meta.ref.native_id)
            now = int(time.time() * 1000)
            with closing(sqlite3.connect(folder / "session.sqlite")) as db:

                def put(data: bytes) -> bytes:
                    digest = hashlib.sha256(data).digest()
                    db.execute("INSERT INTO cursorDiskKV VALUES (?, ?)", (f"agentKv:blob:{digest.hex()}", data))
                    return digest

                key = f"agentKv:blob:{stored['latestRootBlobIdHex']}"
                (root,) = db.execute("SELECT value FROM cursorDiskKV WHERE key = ?", (key,)).fetchone()
                user = put(protobuf.encode([(1, b"and then?"), (2, str(uuid.uuid4()).encode()), (25, now)]))
                turn = put(protobuf.encode([(1, protobuf.encode([(1, user), (3, str(uuid.uuid4()).encode())]))]))
                changed = put(protobuf.encode([*protobuf.fields(root), (8, turn)]))
                db.commit()
            stored |= {"latestRootBlobIdHex": changed.hex(), "updatedAtMs": now}
            (folder / "meta.json").write_text(json.dumps(stored, separators=(",", ":")))

        return go_on

    def one(self, api: Api, native: str) -> SessionMeta:
        return next(m for m in self.listed(api, "cursor-cli") if m.ref.native_id == native)

    def forked(self, api: Api, native: str, **params: Any) -> SessionMeta:
        known = {m.key for m in self.listed(api, "cursor-cli")}
        self.apply(api, "fork", {"session": self.one(api, native).key, "title": "The fork", **params})
        (new,) = [m for m in self.listed(api, "cursor-cli") if m.key not in known]
        return new

    def test_a_delete_takes_the_sub_agents_and_leaves_the_clis_marker(self, api: Api, profile: Profile) -> None:
        before = held_in(profile.root)

        _plan, done = self.apply(api, "delete", {"session": self.one(api, PARENT).key})

        host = profile.root / "agent-host"
        assert not session_dir(profile.root, PARENT).exists()
        assert not session_dir(profile.root, CHILD).exists()
        left = "\n".join(items(host / "data.sqlite"))
        assert PARENT not in left
        assert CHILD not in left
        assert (host / "deleted-sessions" / PARENT).read_bytes() == b""
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    def test_a_renamed_session_is_named_as_after_the_clis_own_rename(self, api: Api, profile: Profile) -> None:
        self.apply(api, "rename", {"session": self.one(api, TOOLS).key, "title": "Hand renamed"})

        folder = session_dir(profile.root, TOOLS)
        assert (folder / "grok-manual-title").read_bytes() == b"Hand renamed"
        assert meta_of(profile.root, TOOLS)["title"] == "Hand renamed"
        assert json.loads(items(folder / "session.sqlite")["agentHost:listingProjection"])["title"] == "Hand renamed"

    def test_a_new_session_is_one_the_cli_owns(self, api: Api, profile: Profile) -> None:
        new = self.forked(api, TOOLS)

        native = new.ref.native_id
        owned = json.loads(items(profile.root / "agent-host" / "data.sqlite")[f"agentHostDaemon:execConfig:{native}"])
        assert owned["owningClientInstanceId"] == "grok-tui"
        assert owned["workspacePaths"] == [str(new.cwd)]
        assert Path(owned["projectDir"]).parent.name == "projects"
        inside = items(session_dir(profile.root, native) / "session.sqlite")
        assert json.loads(inside["agentHost:owningClientInstanceId"]) == "grok-tui"
        root = meta_of(profile.root, native)["latestRootBlobIdHex"]
        assert json.loads(inside["agentHost:sessionManifest"])["latestRootBlobIdHex"] == root

    def test_what_a_fork_leaves_out_is_nowhere_in_it(self, api: Api, profile: Profile) -> None:
        meta = self.one(api, TOOLS)
        was = self.read(api, meta)
        prompt = next(m for m in was.messages if m.role == "user")
        reply = was.messages[was.messages.index(prompt) + 1]
        texts = [b.text for m in (prompt, reply) for b in m.blocks if isinstance(b, TextBlock)]

        new = self.forked(api, TOOLS, remove=[prompt.id, reply.id])

        held = everything(session_dir(profile.root, new.ref.native_id))
        assert not [text for text in texts if text in held]
        assert ("user", "thanks a lot") in said(self.read(api, new))

    def test_a_trimmed_output_is_nowhere_in_the_fork(self, api: Api, profile: Profile) -> None:
        was = self.read(api, self.one(api, TOOLS))
        result = next(
            b for m in was.messages for b in m.blocks if isinstance(b, ToolResultBlock) and "hello" in b.output
        )

        new = self.forked(api, TOOLS, trim_outputs=[result.call_id])

        outputs = {
            b.call_id: b.output
            for m in self.read(api, new).messages
            for b in m.blocks
            if isinstance(b, ToolResultBlock)
        }
        assert outputs[result.call_id] == PLACEHOLDER
        assert str(result.output) not in everything(session_dir(profile.root, new.ref.native_id))

    def test_a_message_the_cli_changed_since_the_plan_is_not_edited(
        self, api: Api, profile: Profile, continue_session: Callable[[SessionMeta], None]
    ) -> None:
        meta = self.one(api, TOOLS)
        message = next(m for m in self.read(api, meta).messages if m.role == "user")
        plan = api.services.writes.build("edit", {"session": meta.key, "message": message.id, "text": "mine"})
        continue_session(meta)
        api.services.settings.safety.live_window_seconds = 0

        with pytest.raises(PlanRefused) as refused:
            api.services.writes.apply_now(plan)

        assert refused.value.code == "HASH_CONFLICT"

    def test_every_turn_of_a_new_session_has_a_prompt(self, api: Api, profile: Profile) -> None:
        """The CLI loads no session with a turn that has none: a reply kept without its prompt gets an empty one, and
        so does the note at the end of a transfer. An empty prompt is no message."""
        was = self.read(api, self.one(api, TOOLS))
        last = [m for m in was.messages if m.role == "user"][-1]

        new = self.forked(api, TOOLS, remove=[last.id])
        claude = next(m for m in self.listed(api, "claude") if m.cwd is not None)
        _plan, sent = self.send(api, claude, profile)
        adapter = api.services.registry.get("cursor-cli")
        assert adapter is not None
        noted = adapter.adapter.plan_import(  # type: ignore[attr-defined]
            self.read(api, claude),
            profile,
            "/home/user/p",
            str(uuid.uuid4()),
            "Noted",
            closing_note="The plan is next.",
        )
        for action in noted.actions:
            execute(action)

        for native in (new.ref.native_id, sent.ref.native_id, noted.native_id):
            assert prompts_missing(session_dir(profile.root, native)) == 0
        assert all(m.blocks for m in self.read(api, new).messages)
