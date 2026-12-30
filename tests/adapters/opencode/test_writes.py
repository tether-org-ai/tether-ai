"""What Tether.ai changes in OpenCode's database: through the plan, the engine and undo, on the real schema."""

import json
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.opencode.databases import count, rows_of
from tests.api.conftest import Api
from tests.api.write_contract import WriteContract, held_in, said
from tether.adapters.base import AgentAdapter
from tether.adapters.opencode.adapter import Adapter
from tether.adapters.sdk.forking import PLACEHOLDER
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta
from tether.domain.uir import ImageBlock, TextBlock, ToolCallBlock, ToolResultBlock
from tether.engine import faults
from tether.engine.engine import WriteFailed
from tether.engine.guards import PlanRefused

FIXTURE = "opencode/2.5.1"
SECRET, ENV_SECRET = "planted-credential" * 3, "planted-env-secret" * 3
TOOLS = "ses_16ae46d3bsgm1jp0p2hjwikuwa"
PARENT, CHILD = "ses_r3i4qak9d81oapt7p3fjax2ofz", "ses_al5nsi4yxbk9ccyubj5fo2x0d8"
FAILED_CALL = "ses_hi9asqb2iok3qoffszj9wojyro"
SWITCHED = "ses_qjxb2j3x1o0yvsxwi9ue6iis8m"
IMAGE = "ses_id2rjsyctci2b15muvc60npz16"
COMPACTED = "ses_0cbys7hu0jx09rklwmsiukl7ey"


def execute(path: Path, statement: str, *values: object) -> int:
    with closing(sqlite3.connect(path)) as db:
        changed = db.execute(statement, values).rowcount
        db.commit()
        return changed


class TestWrites(WriteContract):
    SECRETS = (SECRET, ENV_SECRET)

    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        adapter = Adapter(home=fixture_home(FIXTURE), env={})
        path = adapter.detect()[0].root / "opencode.db"
        execute(
            path,
            "INSERT INTO credential (id, integration_id, label, value, active, time_created, time_updated)"
            " VALUES ('c1', 'anthropic', 'work', ?, 1, 1, 1)",
            SECRET,
        )
        execute(
            path,
            "INSERT INTO env_secret (id, scope, scope_key, name, value, time_created, time_updated)"
            " VALUES ('e1', 'global', 'global', 'TOKEN', ?, 1, 1)",
            ENV_SECRET,
        )
        return adapter

    @pytest.fixture
    def database(self, profile: Profile) -> Path:
        return profile.root / "opencode.db"

    @pytest.fixture
    def continue_session(self, database: Path) -> Callable[[SessionMeta], None]:
        def go_on(meta: SessionMeta) -> None:
            native, now = meta.ref.native_id, int(time.time() * 1000)
            (last,) = rows_of(database, "event_sequence", "aggregate_id", native)
            data = json.dumps({"time": {"created": now}, "text": "and then?", "files": []})
            execute(
                database,
                "INSERT INTO session_message VALUES (?, ?, 'user', ?, ?, ?, ?)",
                f"msg_{native[4:]}",
                native,
                last["seq"] + 1,
                now,
                now,
                data,
            )
            execute(database, "UPDATE event_sequence SET seq = seq + 1 WHERE aggregate_id = ?", native)
            execute(database, "UPDATE session_v2 SET time_updated = ? WHERE id = ?", now, native)

        return go_on

    def one(self, api: Api, native: str) -> SessionMeta:
        return next(m for m in self.listed(api, "opencode") if m.ref.native_id == native)

    def forked(self, api: Api, native: str, **params: Any) -> SessionMeta:
        known = {m.key for m in self.listed(api, "opencode")}
        self.apply(api, "fork", {"session": self.one(api, native).key, "title": "The fork", **params})
        (new,) = [m for m in self.listed(api, "opencode") if m.key not in known]
        return new

    # --- delete --------------------------------------------------------------------------------

    def test_a_delete_leaves_no_row_of_the_session_or_its_sub_agents(
        self, api: Api, profile: Profile, database: Path
    ) -> None:
        execute(database, "INSERT INTO event VALUES ('evt_1', ?, 1, 1, 'x', '{}')", CHILD)
        before, rows = held_in(profile.root), count(database)

        _plan, done = self.apply(api, "delete", {"session": self.one(api, PARENT).key})

        with closing(sqlite3.connect(database)) as db:
            left = "\n".join(db.iterdump())
        assert PARENT not in left
        assert CHILD not in left
        assert count(database)["session_v2"] == rows["session_v2"] - 2
        assert count(database)["event_sequence"] == rows["event_sequence"] - 2
        assert count(database)["event"] == 0
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    # --- edit ----------------------------------------------------------------------------------

    def test_a_reply_kept_in_parts_is_edited_in_its_part(self, api: Api, profile: Profile, database: Path) -> None:
        before, meta = held_in(profile.root), self.one(api, TOOLS)
        message = next(
            m
            for m in reversed(self.read(api, meta).messages)
            if m.role == "assistant" and any(isinstance(b, TextBlock) for b in m.blocks)
        )
        stored = {r["ordinal"]: r["data"] for r in rows_of(database, "session_part", "message_id", message.id)}
        assert stored, "OpenCode 2.5 keeps the parts of a reply in rows of their own"

        plan, done = self.apply(api, "edit", {"session": meta.key, "message": message.id, "text": "Other words."})

        now = {r["ordinal"]: r["data"] for r in rows_of(database, "session_part", "message_id", message.id)}
        (changed,) = [n for n in stored if stored[n] != now[n]]
        assert json.loads(now[changed]) == {**json.loads(stored[changed]), "text": "Other words."}
        assert ("assistant", "Other words.") in said(self.read(api, meta))
        assert any("its own" in w for w in plan.warnings)
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    def test_the_desktop_app_shows_the_new_words_too(self, api: Api, database: Path) -> None:
        meta = self.one(api, SWITCHED)
        prompt = next(m for m in self.read(api, meta).messages if m.role == "user")
        (row,) = rows_of(database, "session_message", "id", prompt.id)
        data = {**json.loads(row["data"]), "metadata": {"displayText": "as typed", "comments": [], "attachments": []}}
        execute(database, "UPDATE session_message SET data = ? WHERE id = ?", json.dumps(data), prompt.id)

        self.apply(api, "edit", {"session": meta.key, "message": prompt.id, "text": "New words"})

        (row,) = rows_of(database, "session_message", "id", prompt.id)
        assert json.loads(row["data"]) == {
            **data,
            "text": "New words",
            "metadata": {**data["metadata"], "displayText": "New words"},
        }

    @pytest.mark.parametrize("native", [TOOLS, IMAGE])
    def test_a_message_opencode_changed_since_the_plan_is_not_edited(
        self, api: Api, database: Path, native: str
    ) -> None:
        meta = self.one(api, native)
        message = next(
            m
            for m in self.read(api, meta).messages
            if m.role == ("assistant" if native == TOOLS else "user")
            and any(isinstance(b, TextBlock) for b in m.blocks)
        )
        params = {"session": meta.key, "message": message.id, "text": "mine"}
        plan = api.services.writes.build("edit", params)
        if native == TOOLS:
            execute(database, "UPDATE session_part SET data = data || ' ' WHERE message_id = ?", message.id)
        else:
            execute(database, "UPDATE session_message SET data = data || ' ' WHERE id = ?", message.id)

        with pytest.raises(PlanRefused) as refused:
            api.services.writes.apply_now(plan)

        assert refused.value.code == "HASH_CONFLICT"

    def test_an_unknown_message_and_a_text_that_is_not_there(self, api: Api) -> None:
        meta = self.one(api, TOOLS)
        first = self.read(api, meta).messages[0].id
        for message, block, code in (("msg_nobody", 0, "NOT_FOUND"), (first, 7, "INVALID_REQUEST")):
            with pytest.raises(PlanRefused) as refused:
                api.services.writes.build(
                    "edit", {"session": meta.key, "message": message, "text": "x", "block": block}
                )
            assert refused.value.code == code

    # --- fork and prune ------------------------------------------------------------------------

    def test_a_fork_keeps_every_kind_of_message(self, api: Api) -> None:
        for native in (TOOLS, PARENT, FAILED_CALL, IMAGE, COMPACTED, SWITCHED):
            was, meta = self.read(api, self.one(api, native)), self.one(api, native)
            new = self.forked(api, native)
            fork = self.read(api, new)
            assert [(m.role, m.blocks) for m in fork.messages] == [(m.role, m.blocks) for m in was.messages]
            assert new.models == meta.models

    def test_the_fork_goes_on_with_the_model_of_the_original(self, api: Api, database: Path) -> None:
        (original,) = rows_of(database, "session_v2", "id", SWITCHED)
        assert original["model"]
        (fork,) = rows_of(database, "session_v2", "id", self.forked(api, SWITCHED).ref.native_id)
        assert (fork["model"], fork["directory"], fork["project_id"], fork["path"]) == (
            original["model"],
            original["directory"],
            original["project_id"],
            original["path"],
        )

    def test_an_output_is_shortened_and_its_call_stays(self, api: Api, database: Path) -> None:
        was = self.read(api, self.one(api, TOOLS))
        calls = [b for m in was.messages for b in m.blocks if isinstance(b, ToolCallBlock)]
        outputs = {b.call_id: b.output for m in was.messages for b in m.blocks if isinstance(b, ToolResultBlock)}
        chosen = max(calls, key=lambda c: len(str(outputs.get(c.call_id, ""))))

        new = self.forked(api, TOOLS, trim_outputs=[chosen.call_id])

        fork = self.read(api, new)
        now = {b.call_id: b.output for m in fork.messages for b in m.blocks if isinstance(b, ToolResultBlock)}
        assert now == {**outputs, chosen.call_id: PLACEHOLDER}
        assert [b for m in fork.messages for b in m.blocks if isinstance(b, ToolCallBlock)] == calls
        parts = [
            part
            for row in rows_of(database, "session_message", "session_id", new.ref.native_id)
            for part in json.loads(row["data"]).get("content", [])
            if isinstance(part, dict) and part.get("id") == chosen.call_id
        ]
        assert [p["state"]["metadata"] for p in parts] == [{}], "it holds the output a second time"

    def test_what_was_removed_is_nowhere_in_the_fork(self, api: Api, database: Path) -> None:
        was = self.read(api, self.one(api, COMPACTED))
        summary = next(m for m in was.messages if m.role == "system")
        first = next(m for m in was.messages if m.role == "user")
        text = next(b.text for b in first.blocks if isinstance(b, TextBlock))
        execute(
            database,
            "UPDATE session_message SET data = json_set(data, '$.summary', ?) WHERE id = ?",
            f"They asked: {text} and got it. {'x' * 20}",
            summary.id,
        )
        assert len(text) >= 16

        new = self.forked(api, COMPACTED, remove=[first.id])

        kept = "\n".join(r["data"] for r in rows_of(database, "session_message", "session_id", new.ref.native_id))
        assert text not in kept
        assert "and got it" in kept

    def test_a_compaction_names_the_forks_own_messages(self, api: Api, database: Path) -> None:
        def kept_from(native: str) -> list[str]:
            rows = rows_of(database, "session_message", "session_id", native)
            return [json.loads(r["data"])["metadata"]["keepID"] for r in rows if r["type"] == "compaction"]

        def ids(native: str) -> list[str]:
            rows = rows_of(database, "session_message", "session_id", native)
            return [r["id"] for r in sorted(rows, key=lambda r: r["seq"])]

        (old,) = kept_from(COMPACTED)
        new = self.forked(api, COMPACTED).ref.native_id
        assert kept_from(new) == [ids(new)[ids(COMPACTED).index(old)]]
        pruned = self.forked(api, COMPACTED, remove=[old]).ref.native_id
        assert kept_from(pruned)[0] in ids(pruned), "the message it kept is gone, so it keeps from the next one"

    def test_a_picture_is_copied(self, api: Api, database: Path) -> None:
        picture = {"data": "iVBORw0KGgo=", "mime": "image/png", "source": {"type": "inline"}, "name": "red.png"}
        change = "UPDATE session_message SET data = json_set(data, '$.files', json(?)) WHERE session_id = ? AND seq = ?"
        first = min(r["seq"] for r in rows_of(database, "session_message", "session_id", IMAGE) if r["type"] == "user")
        assert execute(database, change, json.dumps([picture]), IMAGE, first)

        fork = self.read(api, self.forked(api, IMAGE))
        assert [b.data_b64 for m in fork.messages for b in m.blocks if isinstance(b, ImageBlock)] == ["iVBORw0KGgo="]

    # --- the engine ----------------------------------------------------------------------------

    @pytest.mark.parametrize("kind", ["delete", "rename", "fork", "edit"])
    def test_a_failure_at_every_point_puts_the_rows_back(
        self, api: Api, profile: Profile, monkeypatch: pytest.MonkeyPatch, kind: str
    ) -> None:
        meta = self.one(api, PARENT)
        prompt = next(m.id for m in self.read(api, meta).messages if m.role == "user")
        params = {"session": meta.key, "title": "Other", "message": prompt, "text": "Other"}
        before = held_in(profile.root)
        monkeypatch.setenv("TETHER_DEV", "1")
        for point in ("after_snapshot", "after_start", "after_action:1", "after_record", "before_commit"):
            monkeypatch.setenv("TETHER_FAULT", point)
            plan = api.services.writes.build(kind, params)
            with pytest.raises((WriteFailed, faults.FaultInjected)):
                api.services.writes.apply_now(plan)
            assert held_in(profile.root) == before, point
