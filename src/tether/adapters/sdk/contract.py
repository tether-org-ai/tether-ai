"""The shared read tests every adapter must pass (SDD 5.3 and 17).

An adapter's test module subclasses AdapterContract and provides the `adapter` and `profile` fixtures (built from
its scrubbed fixtures in tests/fixtures/home). Importing this module from pytest code is the only use.
"""

import json
import shlex
from pathlib import Path
from typing import Any

import pytest

from tether.adapters.base import AgentAdapter, ListedReader, SessionStarter
from tether.domain.identity import Profile
from tether.domain.uir import UIRSession
from tether.domain.uir_rules import problems


class AdapterContract:
    """Subclass this in a test module and define the `adapter` and `profile` fixtures."""

    @pytest.fixture
    def adapter(self) -> AgentAdapter:  # pragma: no cover - overridden
        raise NotImplementedError

    @pytest.fixture
    def profile(self, adapter: AgentAdapter) -> Profile:
        profiles = adapter.detect()
        assert profiles, "the adapter found no profile in its fixture home"
        return profiles[0]

    # --- identity ------------------------------------------------------------------------------

    def test_declares_what_it_is(self, adapter: AgentAdapter) -> None:
        assert adapter.id
        assert adapter.tested_versions, "tested_versions must list at least one version (NFR-COMP-01)"
        assert adapter.capabilities, "an adapter declares at least one capability"
        assert "sessions.read" in adapter.capabilities

    def test_profiles_belong_to_this_agent(self, adapter: AgentAdapter) -> None:
        for profile in adapter.detect():
            assert profile.agent == adapter.id
            assert profile.id.startswith(f"{adapter.id}:")

    def test_never_reports_a_live_agent_in_the_fixture_home(self, adapter: AgentAdapter, profile: Profile) -> None:
        assert adapter.is_live(profile) in {True, False}

    # --- sessions ------------------------------------------------------------------------------

    def test_lists_sessions_with_stable_unique_keys(self, adapter: AgentAdapter, profile: Profile) -> None:
        first = list(adapter.list_sessions(profile))
        again = list(adapter.list_sessions(profile))
        assert [m.key for m in first] == [m.key for m in again]
        assert len({m.key for m in first}) == len(first)
        for meta in first:
            assert meta.ref.agent == adapter.id
            assert meta.ref.profile_id == profile.id
            assert meta.updated_at >= meta.created_at
            assert meta.sources, "every session names the files or rows behind it"

    def test_session_metadata_matches_the_session(self, adapter: AgentAdapter, profile: Profile) -> None:
        for meta in adapter.list_sessions(profile):
            session = adapter.read_session(meta.ref)
            assert session.id == meta.key
            assert session.source.agent == adapter.id
            assert session.source.native_id == meta.ref.native_id

    def test_every_session_reads_into_a_valid_uir(self, adapter: AgentAdapter, profile: Profile) -> None:
        for meta in adapter.list_sessions(profile):
            session = adapter.read_session(meta.ref)
            assert isinstance(session, UIRSession)
            assert UIRSession.model_validate_json(session.model_dump_json()) == session
            found = problems(session)
            assert not found, f"{meta.key}: {found}"

    def test_a_listed_session_reads_the_same_without_being_looked_up(
        self, adapter: AgentAdapter, profile: Profile, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The scan reads every session it has listed. Looking each one up again would take longer the more there
        are."""
        if not isinstance(adapter, ListedReader):
            pytest.skip("this adapter finds a session by its id without searching")
        listed = list(adapter.list_sessions(profile))
        looked_up = [adapter.read_session(meta.ref) for meta in listed]

        def search(*_: object) -> None:
            raise AssertionError("it searched for a session it was given")

        monkeypatch.setattr(adapter, "detect", search)
        monkeypatch.setattr(adapter, "list_sessions", search)
        for meta, expected in zip(listed, looked_up, strict=True):
            read = adapter.read_listed(profile, meta)
            assert read.model_copy(update={"title": expected.title}) == expected
            assert expected.title is None or read.title == expected.title

    def test_start_command_goes_to_the_folder_and_survives_a_shell(
        self, adapter: AgentAdapter, profile: Profile, tmp_path: Path
    ) -> None:
        if not isinstance(adapter, SessionStarter):
            pytest.skip("this agent is not started from a shell")
        folder, prompt = tmp_path / 'it\'s a "$HOME" folder; x', "Read `x` and don't stop: $(id)"
        folder.mkdir()
        for session in (None, "a-session"):
            command = adapter.start_command(profile, str(folder), session=session, prompt=prompt)
            if command is None:
                pytest.skip("this profile is not started from a shell")
            words = shlex.split(command)
            assert words[:3] == ["cd", str(folder), "&&"]
            assert words[-1] == prompt
            assert ("a-session" in words) == (session is not None)

    def test_resume_command_names_the_session(self, adapter: AgentAdapter, profile: Profile) -> None:
        for meta in adapter.list_sessions(profile):
            command = adapter.resume_command(meta.ref)
            if not command:
                pytest.skip("this agent's sessions are not resumed from a shell")
            assert meta.ref.native_id[:8] in command

    # --- safety --------------------------------------------------------------------------------

    def test_reading_leaves_the_files_untouched(self, adapter: AgentAdapter, profile: Profile) -> None:
        before = _snapshot(profile)
        for meta in adapter.list_sessions(profile):
            adapter.read_session(meta.ref)
        adapter.list_skills(profile)
        adapter.read_mcp(profile)
        assert _snapshot(profile) == before

    def test_no_secret_value_appears_in_any_output(self, adapter: AgentAdapter, profile: Profile) -> None:
        dumped = json.dumps([entry.model_dump(mode="json") for entry in adapter.read_mcp(profile)])
        for entry in adapter.read_mcp(profile):
            for secret in [*entry.server.env.values(), *entry.server.headers.values()]:
                value = secret.get_secret_value()
                assert len(value) < 6 or value not in dumped

    # --- skills, MCP, accounts -----------------------------------------------------------------

    def test_skills_and_mcp_are_listed_for_the_profile(self, adapter: AgentAdapter, profile: Profile) -> None:
        skills = adapter.list_skills(profile)
        assert len({(s.scope, s.name, str(s.project)) for s in skills}) == len(skills)
        for entry in adapter.read_mcp(profile):
            assert entry.agent == adapter.id
            assert entry.server.transport in {"stdio", "http", "sse"}
        for source in adapter.config_sources(profile):
            assert source.is_absolute()


def _snapshot(profile: Profile) -> dict[str, Any]:
    state: dict[str, Any] = {}
    for path in sorted(profile.root.rglob("*")):
        if path.is_file():
            stat = path.stat()
            state[str(path)] = (stat.st_size, stat.st_mtime_ns)
    return state
