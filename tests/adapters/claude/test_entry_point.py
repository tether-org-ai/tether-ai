from tether.adapters.claude import Adapter
from tether.adapters.registry import load


def test_the_claude_adapter_is_registered_as_a_plug_in() -> None:
    registry = load()
    assert registry.failures == {}
    loaded = registry.get("claude")
    assert loaded is not None
    assert isinstance(loaded.adapter, Adapter)
    assert registry.can("claude", "sessions.read")
    assert not registry.can("claude", "sessions.write"), "v0.1 is read-only"
