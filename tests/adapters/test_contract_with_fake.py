"""The fake adapter must pass the contract kit: that is how the kit itself is tested."""

from pathlib import Path

import pytest

from tests.adapters.fakes import FakeAdapter
from tether.adapters.base import AgentAdapter
from tether.adapters.sdk.contract import AdapterContract


class TestFakeAdapter(AdapterContract):
    @pytest.fixture
    def adapter(self, tmp_path: Path) -> AgentAdapter:
        (tmp_path / "s1.jsonl").write_text("{}\n")
        return FakeAdapter(tmp_path)


class TestTheKitCatchesBrokenAdapters:
    def test_an_adapter_that_writes_while_reading_is_caught(self, tmp_path: Path) -> None:
        class Writer(FakeAdapter):
            def read_session(self, ref):  # type: ignore[no-untyped-def]
                (self.root / "touched.txt").write_text("x")
                return super().read_session(ref)

        (tmp_path / "s1.jsonl").write_text("{}\n")
        adapter = Writer(tmp_path)
        contract = AdapterContract()
        profile = adapter.detect()[0]
        with pytest.raises(AssertionError):
            contract.test_reading_leaves_the_files_untouched(adapter, profile)

    def test_an_adapter_without_tested_versions_is_caught(self, tmp_path: Path) -> None:
        adapter = FakeAdapter(tmp_path)
        adapter.tested_versions = []
        with pytest.raises(AssertionError, match="tested_versions"):
            AdapterContract().test_declares_what_it_is(adapter)
