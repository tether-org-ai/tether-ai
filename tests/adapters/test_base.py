from pathlib import Path

from tests.adapters.fakes import FakeAdapter
from tether.adapters.base import WRITE_CAPABILITIES, AgentAdapter


def test_the_fake_adapter_satisfies_the_protocol(tmp_path: Path) -> None:
    assert isinstance(FakeAdapter(tmp_path), AgentAdapter)


def test_an_incomplete_adapter_does_not(tmp_path: Path) -> None:
    class Partial:
        id = "partial"

    assert not isinstance(Partial(), AgentAdapter)


def test_write_capabilities_are_the_ones_that_change_files() -> None:
    assert {"sessions.write", "skills.write", "mcp.write", "sessions.import-native"} == set(WRITE_CAPABILITIES)
    assert "sessions.read" not in WRITE_CAPABILITIES
