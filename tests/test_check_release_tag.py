"""scripts/check_release_tag.py: a publish is refused when its tag, pyproject.toml, uv.lock or branch disagree (Tier 8,
Review Focus 2)."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_release_tag.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_release_tag", SCRIPT)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


check = load_script()


def project(tmp_path: Path, version: str = "0.1.0", locked: str | None = None) -> tuple[Path, Path]:
    """A pyproject.toml at `version` and a uv.lock whose tether-hub entry is at `locked` (default: the same)."""
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(f'[project]\nname = "tether-hub"\nversion = "{version}"\n')
    lock = tmp_path / "uv.lock"
    lock.write_text(
        "version = 1\n\n"
        '[[package]]\nname = "fastapi"\nversion = "9.9.9"\n\n'
        f'[[package]]\nname = "tether-hub"\nversion = "{locked or version}"\nsource = {{ editable = "." }}\n'
    )
    return pyproject, lock


def test_a_matching_tag_returns_the_version(tmp_path: Path) -> None:
    assert check.check_release("v0.1.0", *project(tmp_path), on_main=True) == "0.1.0"


@pytest.mark.parametrize("tag", ["0.1.0", "v0.1", "v0.1.0-rc1", "v0.1.0rc1", "v0.1.0.post1", "release-0.1.0", ""])
def test_a_tag_without_v_or_with_a_suffix_is_refused(tmp_path: Path, tag: str) -> None:
    with pytest.raises(check.ReleaseError, match=r"vX\.Y\.Z"):
        check.check_release(tag, *project(tmp_path), on_main=True)


def test_a_pyproject_version_that_differs_is_refused(tmp_path: Path) -> None:
    with pytest.raises(check.ReleaseError, match=r"pyproject\.toml.*0\.0\.0"):
        check.check_release("v0.1.0", *project(tmp_path, version="0.0.0", locked="0.1.0"), on_main=True)


def test_a_stale_lock_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(check.ReleaseError, match=r"uv\.lock.*0\.0\.0"):
        check.check_release("v0.1.0", *project(tmp_path, locked="0.0.0"), on_main=True)


def test_a_lock_file_without_the_package_is_refused(tmp_path: Path) -> None:
    pyproject, lock = project(tmp_path)
    lock.write_text('version = 1\n\n[[package]]\nname = "fastapi"\nversion = "0.1.0"\n')
    with pytest.raises(check.ReleaseError, match=r"uv\.lock.*tether-hub"):
        check.check_release("v0.1.0", pyproject, lock, on_main=True)


def test_a_tag_that_is_not_on_main_is_refused(tmp_path: Path) -> None:
    with pytest.raises(check.ReleaseError, match="main"):
        check.check_release("v0.1.0", *project(tmp_path), on_main=False)


def test_the_command_prints_the_version_or_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(check, "is_on_main", lambda tag: tag == "v0.1.0")
    assert check.main(["v0.1.0"]) == 0
    assert capsys.readouterr().out == "0.1.0\n"
    assert check.main(["v0.2.0"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "0.2.0" in captured.err


def test_only_a_release_tag_is_handed_to_git(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(check.subprocess, "run", lambda args, **_: calls.append(args))
    assert check.is_on_main("--output=/tmp/x") is False
    assert calls == []
