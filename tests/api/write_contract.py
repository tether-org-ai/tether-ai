"""What every agent Tether.ai writes to must pass, whether it keeps sessions in files or in one database: each change
goes through the plan, the engine and the check after it, shows in the index, touches no other session, and comes back
with undo (SDD 5.3, 5.7, 17).

Subclass `WriteContract` in the agent's test module and define `adapter`, `continue_session` and, when the agent keeps
credentials next to its sessions, `SECRETS`.
"""

import hashlib
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api, signed_in_api
from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import Profile
from tether.domain.operations import Operation, WritePlan
from tether.domain.paths import PathRewrite
from tether.domain.session import SessionMeta
from tether.domain.transfer import user_words
from tether.domain.uir import TextBlock, ToolCallBlock, ToolResultBlock, UIRMessage, UIRSession
from tether.domain.uir_rules import active_path, problems
from tether.index.repo import Repo

CLAUDE_FIXTURE = "claude/2.1.339"


def held_in(root: Path) -> dict[str, str]:
    """What an agent's folder holds. A database counts by its content: undo puts back its rows, not its pages."""
    found: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        name = str(path.relative_to(root))
        if name.endswith(("-wal", "-shm", "-journal")):
            continue
        if path.read_bytes()[:15] == b"SQLite format 3":
            with closing(sqlite3.connect(path)) as conn:
                found[name] = "\n".join(sorted(conn.iterdump()))
        else:
            found[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def said(session: UIRSession) -> list[tuple[str, str]]:
    """The conversation a person reads, as (role, text)."""
    return [
        (m.role, b.text)
        for m in active_path(session)
        if m.role in ("user", "assistant")
        for b in m.blocks
        if isinstance(b, TextBlock) and b.text.strip()
    ]


def typed(session: UIRSession) -> list[str]:
    return [text for role, text in said(session) if role == "user"]


class WriteContract:
    SECRETS: tuple[str, ...] = ()
    """Credentials planted in the agent's folder. They must reach no file of Tether.ai's."""
    NUMBERED_MESSAGES = False
    """The agent numbers the messages of each session from 0 and gives them no id of their own."""

    @pytest.fixture
    def adapter(self) -> AgentAdapter:  # pragma: no cover - overridden
        """An adapter over a folder of its own with two sessions or more, one of them with four messages or more."""
        raise NotImplementedError

    @pytest.fixture
    def continue_session(self) -> Callable[[SessionMeta], None]:  # pragma: no cover - overridden
        """What the agent does when the person goes on with a session: one more message in it."""
        raise NotImplementedError

    @pytest.fixture
    def api(self, adapter: AgentAdapter, fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
        home = fixture_home(CLAUDE_FIXTURE)
        claude = ClaudeAdapter(home=home, env={}, platform="linux")
        registry = Registry(
            adapters={
                "claude": LoadedAdapter("claude", claude, set(claude.capabilities)),
                adapter.id: LoadedAdapter(adapter.id, adapter, set(adapter.capabilities)),
            }
        )
        with signed_in_api(registry, tmp_path, home) as opened:
            opened.services.settings.enable_writes = True
            yield opened
            self._no_secret_in(opened)

    @pytest.fixture
    def profile(self, adapter: AgentAdapter) -> Profile:
        return adapter.detect()[0]

    @pytest.fixture
    def session(self, api: Api, adapter: AgentAdapter) -> SessionMeta:
        """The session with the most messages."""
        return max(self.listed(api, adapter.id), key=lambda m: (m.message_count, m.key))

    # --- what a person sees --------------------------------------------------------------------

    def listed(self, api: Api, agent: str) -> list[SessionMeta]:
        with api.services.index() as conn:
            keys = [r[0] for r in conn.execute("SELECT key FROM sessions WHERE agent = ? ORDER BY key", (agent,))]
            return [meta for key in keys if (meta := Repo(conn).get_session(key)) is not None]

    def read(self, api: Api, meta: SessionMeta) -> UIRSession:
        loaded = api.services.registry.get(meta.ref.agent)
        assert loaded is not None
        return loaded.adapter.read_session(meta.ref)

    def apply(self, api: Api, kind: str, params: dict[str, Any]) -> tuple[WritePlan, Operation]:
        plan = api.services.writes.build(kind, params)
        assert len(plan.preview) == len(plan.actions) > 0, "the preview says what happens to each file"
        assert all(item.summary for item in plan.preview)
        done = api.services.writes.apply_now(plan)
        assert done.status == "applied", done.error
        return plan, done

    def rescan(self, api: Api, meta: SessionMeta) -> None:
        scanner = api.services.new_scanner()
        try:
            scanner.rescan({meta.ref.profile_id})
        finally:
            scanner.conn.close()

    def _no_secret_in(self, api: Api) -> None:
        folder = api.services.data.root
        for path in (p for p in folder.rglob("*") if p.is_file()):
            content = path.read_bytes()
            assert not any(secret.encode() in content for secret in self.SECRETS), f"a credential is in {path.name}"

    # --- the changes ---------------------------------------------------------------------------

    def test_a_deleted_session_is_gone_and_comes_back(
        self, api: Api, adapter: AgentAdapter, profile: Profile, session: SessionMeta
    ) -> None:
        before, others = held_in(profile.root), [m for m in self.listed(api, adapter.id) if m.key != session.key]
        assert others, "the fixture needs a second session"
        kept = [self.read(api, m) for m in others]

        _plan, done = self.apply(api, "delete", {"session": session.key})

        assert [m.key for m in self.listed(api, adapter.id)] == [m.key for m in others]
        assert [self.read(api, m) for m in others] == kept
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before
        assert session.key in {m.key for m in self.listed(api, adapter.id)}

    def test_a_renamed_session_has_the_name_everywhere(
        self, api: Api, adapter: AgentAdapter, profile: Profile, session: SessionMeta
    ) -> None:
        before, conversation = held_in(profile.root), self.read(api, session).messages

        _plan, done = self.apply(api, "rename", {"session": session.key, "title": "A name, l'été ✓"})

        renamed = next(m for m in self.listed(api, adapter.id) if m.key == session.key)
        assert renamed.title == self.read(api, session).title == "A name, l'été ✓"
        assert self.read(api, session).messages == conversation
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    def test_an_edited_message_changes_and_no_other_does(
        self, api: Api, profile: Profile, session: SessionMeta
    ) -> None:
        before, was = held_in(profile.root), self.read(api, session)
        message = next(
            m
            for m in was.messages
            if m.role == "user" and any(isinstance(b, TextBlock) and b.text.strip() for b in m.blocks)
        )

        params = {"session": session.key, "message": message.id, "text": 'New "words"\nand l\'été ✓'}
        _plan, done = self.apply(api, "edit", params)

        now = self.read(api, session)
        assert [m.id for m in now.messages] == [m.id for m in was.messages]
        changed = [m.id for m, old in zip(now.messages, was.messages, strict=True) if m.blocks != old.blocks]
        assert changed == [message.id]
        assert 'New "words"\nand l\'été ✓' in typed(now)
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    def test_a_fork_is_a_second_session_with_the_same_words(
        self, api: Api, adapter: AgentAdapter, profile: Profile, session: SessionMeta
    ) -> None:
        before, was = held_in(profile.root), self.read(api, session)
        known = {m.key for m in self.listed(api, adapter.id)}

        _plan, done = self.apply(api, "fork", {"session": session.key, "title": "The fork"})

        (new,) = [m for m in self.listed(api, adapter.id) if m.key not in known]
        fork = self.read(api, new)
        assert (new.title, said(fork)) == ("The fork", said(was))
        assert problems(fork) == []
        assert self.read(api, session) == was, "the original is never touched"
        if not self.NUMBERED_MESSAGES:
            assert not {m.id for m in fork.messages} & {m.id for m in was.messages}, "a message belongs to one session"
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    def test_a_fork_leaves_out_what_was_removed(self, api: Api, adapter: AgentAdapter, session: SessionMeta) -> None:
        was = self.read(api, session)
        known = {m.key for m in self.listed(api, adapter.id)}
        gone = [m for m in active_path(was) if m.role in ("user", "assistant") and self._says_something(m)][1]

        self.apply(api, "fork", {"session": session.key, "remove": [gone.id], "title": "Shorter"})

        (new,) = [m for m in self.listed(api, adapter.id) if m.key not in known]
        fork = self.read(api, new)
        assert problems(fork) == []
        words = [b.text for b in gone.blocks if isinstance(b, TextBlock) and b.text.strip()]
        assert len(said(fork)) == len(said(was)) - len(words)

    def test_a_fork_into_another_folder_belongs_there(
        self, api: Api, adapter: AgentAdapter, profile: Profile, session: SessionMeta, tmp_path: Path
    ) -> None:
        before, was = held_in(profile.root), self.read(api, session)
        known = {m.key for m in self.listed(api, adapter.id)}
        there = tmp_path / "moved here"
        there.mkdir()

        plan, done = self.apply(api, "fork", {"session": session.key, "cwd": str(there), "title": "Moved"})

        (new,) = [m for m in self.listed(api, adapter.id) if m.key not in known]
        fork = self.read(api, new)
        assert str(new.cwd) == fork.cwd == str(there)
        assert was.cwd is not None
        assert said(fork) == [(role, PathRewrite(was.cwd, str(there))(text)) for role, text in said(was)]
        assert any(str(there) in note for note in plan.warnings), "the preview says what is rewritten"
        assert self.read(api, session) == was
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    def test_a_brief_starts_a_fresh_session_in_the_same_agent(
        self, api: Api, adapter: AgentAdapter, profile: Profile, session: SessionMeta
    ) -> None:
        before, was = held_in(profile.root), self.read(api, session)
        known = {m.key for m in self.listed(api, adapter.id)}

        _, done = self.apply(api, "handoff", {"session": session.key, "target": profile.id, "text": "Go on with X."})

        (new,) = [m for m in self.listed(api, adapter.id) if m.key not in known]
        assert said(self.read(api, new)) == [("user", "Go on with X.")]
        assert self.read(api, session) == was
        api.services.writes.undo_now(done.id)
        assert held_in(profile.root) == before

    @staticmethod
    def _says_something(message: UIRMessage) -> bool:
        return any(isinstance(b, TextBlock) and b.text.strip() for b in message.blocks) and not any(
            isinstance(b, (ToolCallBlock, ToolResultBlock)) for b in message.blocks
        )

    # --- between agents ------------------------------------------------------------------------

    def send(self, api: Api, source: SessionMeta, target: Profile) -> tuple[WritePlan, SessionMeta]:
        plan, _done = self.apply(api, "transfer", {"session": source.key, "target": target.id})
        found = next(m for m in self.listed(api, target.agent) if m.key == plan.provenance["target_key"])
        return plan, found

    def test_a_claude_session_arrives_and_is_updated_when_it_is_sent_again(
        self,
        api: Api,
        adapter: AgentAdapter,
        profile: Profile,
        continue_session: Callable[[SessionMeta], None],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        source = max(
            (m for m in self.listed(api, "claude") if m.cwd is not None), key=lambda m: (m.message_count, m.key)
        )
        known = {m.key for m in self.listed(api, adapter.id)}
        original = self.read(api, source)

        _plan, arrived = self.send(api, source, profile)

        assert arrived.key not in known
        there = self.read(api, arrived)
        assert problems(there) == []
        assert there.cwd == original.cwd
        prompts = [words for t in typed(original) if (words := user_words(t)[0])]
        assert "\n".join(typed(there)) == "\n".join(prompts) != "", "what the person typed, and nothing made up"
        assert self.read(api, source) == original

        again, updated = self.send(api, source, profile)
        assert updated.key == arrived.key, "sent again, it is updated and not added a second time"
        assert again.cautions == [], "nobody went on with it"
        assert said(self.read(api, updated)) == said(there)

        continue_session(updated)
        self.rescan(api, updated)
        monkeypatch.setattr("tether.services.transfer_plans.UPDATE_WINDOW", 0.0)
        api.services.settings.safety.live_window_seconds = 0
        third = api.services.writes.build("transfer", {"session": source.key, "target": profile.id})
        assert any("was continued after it was sent" in c for c in third.cautions)

    def test_a_sent_session_leaves_nothing_after_undo(self, api: Api, profile: Profile) -> None:
        source = next(m for m in self.listed(api, "claude") if m.cwd is not None)
        before = held_in(profile.root)

        _plan, done = self.apply(api, "transfer", {"session": source.key, "target": profile.id})
        api.services.writes.undo_now(done.id)

        assert held_in(profile.root) == before

    def test_a_session_goes_to_claude(self, api: Api, session: SessionMeta) -> None:
        claude = next(m.ref.profile_id for m in self.listed(api, "claude"))
        target = next(p for a in api.services.registry.adapters.values() for p in a.adapter.detect() if p.id == claude)

        _plan, arrived = self.send(api, session, target)

        there, was = self.read(api, arrived), self.read(api, session)
        assert problems(there) == []
        assert "\n".join(typed(there)) == "\n".join(typed(was))
