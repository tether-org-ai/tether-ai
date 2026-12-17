import sys
from pathlib import Path
from typing import Any

import pytest

from tests.adapters.fakes import FakeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.adapters.versions import apply_gates, check, parse_version, run_version_command

TESTED = ["1.0.0", "1.1.0"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2.1.339 (Claude Code)", (2, 1, 339)),
        ("codex-cli 0.177.4", (0, 177, 4)),
        ("v1.5.30-beta.2", (1, 5, 30)),
        ("opencode v2.5.1", (2, 5, 1)),
        ("no version here", None),
    ],
)
def test_parse_version(text: str, expected: tuple[int, ...] | None) -> None:
    assert parse_version(text) == expected


def test_check_classifies_versions() -> None:
    assert check("1.1.0", TESTED).status == "tested"
    assert check("fake 1.0.0", TESTED).status == "tested"
    assert check("1.2.0", TESTED).status == "newer"
    assert check("0.9.0", TESTED).status == "older"
    assert check(None, TESTED).status == "unknown"
    assert check("garbage", TESTED).status == "unknown"
    assert check("1.2.0", TESTED).message is not None
    assert "newer" in (check("1.2.0", TESTED).message or "")


def registry_with(tmp_path: Path, version: str | None) -> Registry:
    adapter = FakeAdapter(tmp_path, version)
    return Registry(adapters={"fake": LoadedAdapter("fake", adapter, set(adapter.capabilities))})


def test_newer_and_unknown_versions_warn_and_block_nothing(tmp_path: Path) -> None:
    for version in ("1.9.0", None):
        registry = registry_with(tmp_path, version)
        gates = apply_gates(registry)
        assert registry.can("fake", "sessions.write")
        assert registry.can("fake", "sessions.read")
        assert registry.adapters["fake"].warnings == [gates["fake"].message]


def test_a_newer_version_says_the_user_decides() -> None:
    message = check("1.9.0", TESTED).message or ""
    assert "newer" in message
    assert "changes are switched off" not in message
    assert "nothing is switched off" in message


def test_tested_and_older_versions_keep_everything(tmp_path: Path) -> None:
    for version in ("1.1.0", "0.5.0"):
        registry = registry_with(tmp_path, version)
        apply_gates(registry)
        assert registry.can("fake", "sessions.write")
        assert not registry.adapters["fake"].warnings


def test_a_failing_version_probe_is_contained(tmp_path: Path) -> None:
    registry = registry_with(tmp_path, "1.1.0")

    def boom(_: Any) -> str:
        raise RuntimeError("no")

    gates = apply_gates(registry, boom)
    assert gates["fake"].status == "unknown"
    assert registry.can("fake", "sessions.write")
    assert any("version check failed" in w for w in registry.adapters["fake"].warnings)


def test_version_command_runs_with_a_timeout_and_is_cached() -> None:
    run_version_command.cache_clear()
    assert run_version_command((sys.executable, "--version")) is not None
    assert run_version_command(("definitely-not-a-command-xyz", "--version")) is None
    assert run_version_command((sys.executable, "-c", "import time; time.sleep(5)"), 0.2) is None
