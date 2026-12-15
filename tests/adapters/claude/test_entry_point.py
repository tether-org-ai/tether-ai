from tether.adapters.claude import Adapter
from tether.adapters.registry import load
from tether.adapters.versions import check


def test_the_claude_adapter_is_registered_as_a_plug_in() -> None:
    registry = load()
    assert registry.failures == {}
    loaded = registry.get("claude")
    assert loaded is not None
    assert isinstance(loaded.adapter, Adapter)
    assert registry.can("claude", "sessions.read")
    assert not registry.can("claude", "sessions.write"), "v0.1 is read-only"


def test_a_newer_claude_than_tested_is_flagged_and_the_tested_one_is_not() -> None:
    adapter = Adapter()
    assert check("2.1.339", adapter.tested_versions).status == "tested"
    assert check("2.1.345", adapter.tested_versions).status == "newer"
