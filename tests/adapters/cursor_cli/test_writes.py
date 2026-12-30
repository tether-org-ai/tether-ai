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
from tests.api.write_contract import WriteContract, held_in
from tether.adapters.base import AgentAdapter
from tether.adapters.cursor_cli.adapter import Adapter
from tether.adapters.sdk import protobuf
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta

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


class TestWrites(WriteContract):
    SECRETS = (SECRET,)
    # the contract's tests of what comes with a later task
    test_an_edited_message_changes_and_no_other_does = None  # type: ignore[assignment]
    test_a_fork_is_a_second_session_with_the_same_words = None  # type: ignore[assignment]
    test_a_fork_leaves_out_what_was_removed = None  # type: ignore[assignment]
    test_a_fork_into_another_folder_belongs_there = None  # type: ignore[assignment]
    test_a_brief_starts_a_fresh_session_in_the_same_agent = None  # type: ignore[assignment]
    test_a_claude_session_arrives_and_is_updated_when_it_is_sent_again = None  # type: ignore[assignment]
    test_a_sent_session_leaves_nothing_after_undo = None  # type: ignore[assignment]
    test_a_session_goes_to_claude = None  # type: ignore[assignment]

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
