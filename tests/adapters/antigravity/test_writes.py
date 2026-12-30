"""What Tether.ai changes in Antigravity's folders, through the plan, the engine and undo: delete and rename. Nothing
else is offered until a conversation written by Tether.ai has been opened by a signed-in program (24.2.1)."""

import os
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.api.conftest import Api
from tests.api.write_contract import WriteContract, held_in
from tether.adapters.antigravity.adapter import Adapter
from tether.adapters.antigravity_cli.adapter import Adapter as CliAdapter
from tether.adapters.base import AgentAdapter
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta
from tether.engine.guards import PlanRefused

DESKTOP, CLI_FIXTURE = "antigravity/2.39.0", "antigravity-cli/1.5.30"
PLAIN = "a1000000-0000-4000-8000-000000000001"
BARE = "a1000000-0000-4000-8000-000000000002"
CHILD = "a1000000-0000-4000-8000-000000000003"


def files_of(app: Path, native: str) -> list[Path]:
    return sorted(p for p in app.rglob("*") if native in str(p.relative_to(app)) and p.is_file())


class TestAntigravityDeleteAndRename(WriteContract):
    SECRETS = ("planted-secret-value",)
    # not written: see the module's note
    test_an_edited_message_changes_and_no_other_does = None  # type: ignore[assignment]
    test_a_fork_is_a_second_session_with_the_same_words = None  # type: ignore[assignment]
    test_a_fork_leaves_out_what_was_removed = None  # type: ignore[assignment]
    test_a_fork_into_another_folder_belongs_there = None  # type: ignore[assignment]
    test_a_brief_starts_a_fresh_session_in_the_same_agent = None  # type: ignore[assignment]
    test_a_claude_session_arrives_and_is_updated_when_it_is_sent_again = None  # type: ignore[assignment]
    test_a_sent_session_leaves_nothing_after_undo = None  # type: ignore[assignment]

    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home(DESKTOP))

    @pytest.fixture
    def continue_session(self) -> Callable[[SessionMeta], None]:
        return lambda _meta: None


def one(contract: WriteContract, api: Api, adapter: AgentAdapter, native: str) -> SessionMeta:
    return next(m for m in contract.listed(api, adapter.id) if m.ref.native_id == native)


class TestAntigravityFiles(TestAntigravityDeleteAndRename):
    # only the tests below, on top of the same fixtures
    test_a_deleted_session_is_gone_and_comes_back = None  # type: ignore[assignment]
    test_a_renamed_session_has_the_name_everywhere = None  # type: ignore[assignment]
    test_a_session_goes_to_claude = None  # type: ignore[assignment]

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

        _plan, done = self.apply(api, "delete", {"session": one(self, api, adapter, PLAIN).key})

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

        self.apply(api, "rename", {"session": one(self, api, adapter, PLAIN).key, "title": 'Say "hi" \\ bye'})

        assert annotation.read_text() == (
            'title:"Say \\"hi\\" \\\\ bye" last_user_view_time:{seconds:1  nanos:5} archived:false\n'
        )

    def test_a_conversation_without_an_annotation_gets_one(
        self, api: Api, adapter: AgentAdapter, profile: Profile
    ) -> None:
        annotation = profile.root / "annotations" / f"{PLAIN}.pbtxt"
        annotation.unlink()

        _plan, done = self.apply(api, "rename", {"session": one(self, api, adapter, PLAIN).key, "title": "New"})

        assert annotation.read_text() == 'title:"New"\n'
        api.services.writes.undo_now(done.id)
        assert not annotation.exists()

    def test_only_delete_and_rename_are_offered(self, api: Api, adapter: AgentAdapter) -> None:
        session = one(self, api, adapter, PLAIN)

        detail = api.client.get(f"/api/sessions/{session.key}").json()

        assert detail["changes"] == ["delete", "rename"]
        assert not api.services.registry.takes_sessions("antigravity")
        for change in ("edit", "fork"):
            with pytest.raises(PlanRefused):
                api.services.writes.build(change, {"session": session.key, "message": "step-0", "text": "x"})


def test_agy_conversations_are_deleted_and_renamed_the_same_way(fixture_home: Callable[..., Path]) -> None:
    adapter = CliAdapter(home=fixture_home(CLI_FIXTURE))
    (profile,) = adapter.detect()
    (meta,) = list(adapter.list_sessions(profile))

    removed = {a.path.relative_to(profile.root).parts[0] for a in adapter.plan_delete(meta) if a.kind == "delete"}
    (renamed,) = adapter.plan_rename(meta, "Another")

    assert removed == {"conversations", "brain", "annotations"}
    assert renamed.path == profile.root / "annotations" / f"{meta.ref.native_id}.pbtxt"
    assert renamed.content is not None
    assert renamed.content.startswith(b'title:"Another" last_user_view_time:')
