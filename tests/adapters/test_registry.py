from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.fakes import FakeAdapter
from tether.adapters.registry import load, strip_write_capabilities


def entry(name: str) -> EntryPoint:
    return EntryPoint(name=name, value=f"fake_module:{name}", group="tether.adapters")


@pytest.fixture
def factory(tmp_path: Path) -> Any:
    class Broken:
        id = "broken"

    def make(ep: EntryPoint) -> Any:
        if ep.name == "good":
            return lambda **_: FakeAdapter(tmp_path)
        if ep.name == "partial":
            return lambda: Broken()
        if ep.name == "twin":
            return lambda: FakeAdapter(tmp_path)
        if ep.name == "import-error":
            raise ModuleNotFoundError("No module named 'missing_dependency'")
        raise AssertionError(ep.name)

    return make


def test_good_adapters_load_and_bad_ones_are_reported_not_fatal(factory: Any) -> None:
    registry = load([entry("good"), entry("partial"), entry("import-error")], factory=factory)
    assert list(registry.adapters) == ["fake"]
    assert set(registry.failures) == {"partial", "import-error"}
    assert "does not implement the adapter contract" in registry.failures["partial"]
    assert "missing_dependency" in registry.failures["import-error"]


def test_two_adapters_with_the_same_id_are_refused(factory: Any) -> None:
    registry = load([entry("good"), entry("twin")], factory=factory)
    assert list(registry.adapters) == ["fake"]
    assert "twin" in registry.failures


def test_settings_can_disable_an_adapter(factory: Any) -> None:
    assert load([entry("good")], disabled=["fake"], factory=factory).adapters == {}
    assert load([entry("good")], disabled=["good"], factory=factory).adapters == {}


def test_capability_checks_and_read_only_downgrade(factory: Any) -> None:
    registry = load([entry("good")], factory=factory)
    assert registry.can("fake", "sessions.write")
    assert not registry.can("nope", "sessions.read")
    loaded = registry.get("fake")
    assert loaded is not None
    strip_write_capabilities(loaded, "newer than tested")
    assert not registry.can("fake", "sessions.write")
    assert registry.can("fake", "sessions.read")
    assert loaded.warnings == ["newer than tested"]
    strip_write_capabilities(loaded, "again")  # nothing left to remove: no second warning
    assert loaded.warnings == ["newer than tested"]


def test_the_real_entry_point_group_loads_without_error() -> None:
    registry = load()
    assert registry.failures == {}


def test_a_home_is_handed_to_every_adapter_and_only_when_one_is_given(tmp_path: Path) -> None:
    seen: list[dict[str, Any]] = []

    def make(ep: EntryPoint) -> Any:
        def build(**kwargs: Any) -> FakeAdapter:
            seen.append(kwargs)
            return FakeAdapter(tmp_path)

        return build

    load([entry("good")], factory=make)
    load([entry("good")], factory=make, home=tmp_path / "dev-home")
    assert seen == [{}, {"home": tmp_path / "dev-home"}]
